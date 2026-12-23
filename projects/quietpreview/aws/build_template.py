from pathlib import Path
import json
B=Path(__file__).resolve().parent
def R(x):return {"Ref":x}
def A(x,a):return {"Fn::GetAtt":[x,a]}
def S(x):return {"Fn::Sub":x}
def resource(t,**p):return {"Type":t,"Properties":p}
def tag(n):return [{"Key":"Name","Value":S("${AWS::StackName}-"+n)},{"Key":"Project","Value":"QuietPreview-Private-SNS"}]
def build():
    resources={}
    def add(n,t,**p):resources[n]=resource(t,**p)
    add("Vpc","AWS::EC2::VPC",CidrBlock="10.93.0.0/16",EnableDnsSupport=True,EnableDnsHostnames=True,Tags=tag("vpc"))
    add("Subnet","AWS::EC2::Subnet",VpcId=R("Vpc"),CidrBlock="10.93.1.0/24",AvailabilityZone=R("AZ"),MapPublicIpOnLaunch=False,Tags=tag("private"))
    add("RouteTable","AWS::EC2::RouteTable",VpcId=R("Vpc"),Tags=tag("local-only"))
    add("RouteAssociation","AWS::EC2::SubnetRouteTableAssociation",SubnetId=R("Subnet"),RouteTableId=R("RouteTable"))
    add("PublisherSG","AWS::EC2::SecurityGroup",VpcId=R("Vpc"),GroupDescription="Publisher: no ingress, HTTPS only to private subnet",SecurityGroupEgress=[{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"CidrIp":"10.93.1.0/24"}],Tags=tag("publisher-sg"))
    add("EndpointSG","AWS::EC2::SecurityGroup",VpcId=R("Vpc"),GroupDescription="SNS endpoint: HTTPS from publisher SG only",SecurityGroupIngress=[{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"SourceSecurityGroupId":R("PublisherSG")}],SecurityGroupEgress=[{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"CidrIp":"10.93.1.0/24"}],Tags=tag("endpoint-sg"))
    add("Topic","AWS::SNS::Topic",TopicName=S("${AWS::StackName}-reports"),KmsMasterKeyId="alias/aws/sns",Tags=tag("reports"))
    add("Queue","AWS::SQS::Queue",QueueName=S("${AWS::StackName}-audit"),SqsManagedSseEnabled=True,MessageRetentionPeriod=600,VisibilityTimeout=30,Tags=tag("audit"))
    add("QueuePolicy","AWS::SQS::QueuePolicy",Queues=[R("Queue")],PolicyDocument={"Version":"2012-10-17","Statement":[{"Sid":"AllowExactTopic","Effect":"Allow","Principal":{"Service":"sns.amazonaws.com"},"Action":"sqs:SendMessage","Resource":A("Queue","Arn"),"Condition":{"ArnEquals":{"aws:SourceArn":R("Topic")},"StringEquals":{"aws:SourceAccount":R("AWS::AccountId")}}}]})
    add("Subscription","AWS::SNS::Subscription",Protocol="sqs",Endpoint=A("Queue","Arn"),TopicArn=R("Topic"),RawMessageDelivery=False)
    resources["Subscription"]["DependsOn"]="QueuePolicy"
    add("PublisherRole","AWS::IAM::Role",AssumeRolePolicyDocument={"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]},Policies=[{"PolicyName":"PublishOnlyLabTopic","PolicyDocument":{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"sns:Publish","Resource":R("Topic")},{"Effect":"Allow","Action":["kms:GenerateDataKey*","kms:Decrypt"],"Resource":S("arn:${AWS::Partition}:kms:${AWS::Region}:${AWS::AccountId}:key/*"),"Condition":{"StringEquals":{"kms:ViaService":S("sns.${AWS::Region}.amazonaws.com")},"ForAnyValue:StringEquals":{"kms:ResourceAliases":"alias/aws/sns"}}}]}}],Tags=tag("publisher-role"))
    add("InstanceProfile","AWS::IAM::InstanceProfile",Roles=[R("PublisherRole")])
    add("Endpoint","AWS::EC2::VPCEndpoint",VpcId=R("Vpc"),VpcEndpointType="Interface",ServiceName=S("com.amazonaws.${AWS::Region}.sns"),SubnetIds=[R("Subnet")],SecurityGroupIds=[R("EndpointSG")],PrivateDnsEnabled=True,PolicyDocument={"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"AWS":A("PublisherRole","Arn")},"Action":"sns:Publish","Resource":R("Topic")}]})
    add("TopicPolicy","AWS::SNS::TopicPolicy",Topics=[R("Topic")],PolicyDocument={"Version":"2012-10-17","Statement":[{"Sid":"DenyPublishOutsidePrivateEndpoint","Effect":"Deny","Principal":"*","Action":"sns:Publish","Resource":R("Topic"),"Condition":{"StringNotEquals":{"aws:sourceVpce":R("Endpoint")}}},{"Sid":"AllowPublisherFromPrivateEndpoint","Effect":"Allow","Principal":{"AWS":A("PublisherRole","Arn")},"Action":"sns:Publish","Resource":R("Topic"),"Condition":{"StringEquals":{"aws:sourceVpce":R("Endpoint")}}}]})
    body="#!/bin/bash\nset -eu\n/usr/bin/python3 - <<'PRIVATE_SNS_PY'\n"+(B/"publisher.py").read_text()+"\nPRIVATE_SNS_PY\n"
    add("Publisher","AWS::EC2::Instance",ImageId=R("AMI"),InstanceType="t3.micro",IamInstanceProfile=R("InstanceProfile"),NetworkInterfaces=[{"DeviceIndex":"0","SubnetId":R("Subnet"),"GroupSet":[R("PublisherSG")],"AssociatePublicIpAddress":False,"DeleteOnTermination":True}],MetadataOptions={"HttpTokens":"required","HttpEndpoint":"enabled"},CreditSpecification={"CPUCredits":"standard"},BlockDeviceMappings=[{"DeviceName":R("RootDevice"),"Ebs":{"VolumeType":"gp3","VolumeSize":R("RootSize"),"Encrypted":True,"KmsKeyId":"alias/aws/ebs","DeleteOnTermination":True}}],UserData={"Fn::Base64":S(body)},Tags=tag("private-publisher"))
    resources["Publisher"]["DependsOn"]=["Endpoint","TopicPolicy","Subscription","RouteAssociation"]
    outputs={k:{"Value":v} for k,v in {"Vpc":R("Vpc"),"Subnet":R("Subnet"),"RouteTable":R("RouteTable"),"Endpoint":R("Endpoint"),"Topic":R("Topic"),"Queue":R("Queue"),"QueueArn":A("Queue","Arn"),"Instance":R("Publisher"),"PublisherSG":R("PublisherSG"),"EndpointSG":R("EndpointSG"),"PublisherRole":A("PublisherRole","Arn")}.items()}
    return {"AWSTemplateFormatVersion":"2010-09-09","Description":"QuietPreview Project 3: synthetic report-ready message over a private SNS interface endpoint; one micro instance, no IGW/NAT/public IP.","Parameters":{"AZ":{"Type":"AWS::EC2::AvailabilityZone::Name"},"AMI":{"Type":"AWS::EC2::Image::Id"},"RootDevice":{"Type":"String"},"RootSize":{"Type":"Number","MinValue":1,"MaxValue":10},"Challenge":{"Type":"String","AllowedPattern":"[a-f0-9]{32}"}},"Resources":resources,"Outputs":outputs}
if __name__=="__main__":(B/"project3-stack.json").write_text(json.dumps(build(),indent=2)+"\n")
