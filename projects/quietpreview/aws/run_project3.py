#!/usr/bin/env python3
"""Deploy, verify and delete the lab using the invoking user's AWS CloudShell."""
import argparse, base64, datetime as dt, json, os, re, subprocess, sys, time, uuid, zipfile
from pathlib import Path
from build_template import build
BASE=Path(__file__).resolve().parent
STATE=BASE/"project3-state.json"
TEMPLATE=BASE/"project3-stack.json"
REGION="us-east-1"
class Stop(RuntimeError):pass
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def j(x):return json.dumps(x,separators=(",",":"))
def aws(s,o,*args):
    p=subprocess.run(["aws",s,o,*map(str,args),"--region",REGION,"--output","json","--no-cli-pager"],capture_output=True,text=True,timeout=90,env={**os.environ,"AWS_PAGER":"","AWS_CLI_AUTO_PROMPT":"off","AWS_MAX_ATTEMPTS":"2"})
    if p.returncode:raise Stop(f"{s} {o}: {p.stderr.strip()}")
    return json.loads(p.stdout) if p.stdout.strip() else {}
def save(m):
    p=STATE.with_suffix(".tmp");p.write_text(json.dumps(m,indent=2));p.chmod(0o600);p.replace(STATE)
def account():return aws("sts","get-caller-identity")["Account"]
def gate():
    p=aws("freetier","get-account-plan-state");c=p.get("accountPlanRemainingCredits",{})
    if not(p.get("accountPlanType")=="FREE" and p.get("accountPlanStatus")=="ACTIVE" and c.get("unit")=="USD" and isinstance(c.get("amount"),(float,int)) and c["amount"]>=5):
        raise Stop("Need AWS-confirmed ACTIVE FREE plan and at least USD 5 remaining. No paid plan or upgrade.")
    expiration=p.get("accountPlanExpirationDate")
    if expiration and dt.datetime.fromisoformat(expiration.replace("Z","+00:00"))-dt.datetime.now(dt.timezone.utc)<dt.timedelta(hours=1):raise Stop("Free plan expires within one hour.")
    return {k:v for k,v in p.items() if k!="accountId"}
def preflight():
    a=account();p=gate()
    t=aws("ec2","describe-instance-types","--instance-types","t3.micro")["InstanceTypes"][0]
    if t.get("FreeTierEligible") is not True:raise Stop("t3.micro eligibility not verified.")
    images=aws("ec2","describe-images","--owners","amazon","--filters","Name=free-tier-eligible,Values=true","Name=architecture,Values=x86_64","Name=name,Values=al2023-ami-*-kernel-*-x86_64","Name=state,Values=available")["Images"]
    candidates=[]
    for im in images:
        for v in im.get("BlockDeviceMappings",[]):
            if v.get("DeviceName")==im.get("RootDeviceName") and 1<=v.get("Ebs",{}).get("VolumeSize",0)<=10 and len(im.get("BlockDeviceMappings",[]))==1:
                candidates.append((im,v["Ebs"]["VolumeSize"]))
    if not candidates:raise Stop("No free-tier eligible official AL2023 image with one 1-10 GiB root volume.")
    im,size=max(candidates,key=lambda x:x[0]["CreationDate"])
    svc=aws("ec2","describe-vpc-endpoint-services","--service-names",f"com.amazonaws.{REGION}.sns")["ServiceDetails"][0]
    offer={v["Location"] for v in aws("ec2","describe-instance-type-offerings","--location-type","availability-zone","--filters","Name=instance-type,Values=t3.micro")["InstanceTypeOfferings"]}
    zones=sorted(set(svc["AvailabilityZones"]) & offer)
    if not zones:raise Stop("No shared AZ for SNS endpoint and t3.micro.")
    # SNS can lazily provision its AWS-managed key on first encrypted publish.
    cfg={"AZ":zones[0],"AMI":im["ImageId"],"RootDevice":im["RootDeviceName"],"RootSize":str(size)}
    print(json.dumps({"free_plan":p,"region":REGION,"configuration":cfg},indent=2),flush=True)
    return a,p,cfg
def describe(m):
    try:return aws("cloudformation","describe-stacks","--stack-name",m.get("id",m["name"]))["Stacks"][0]
    except Stop as e:
        if "does not exist" in str(e):return None
        raise
def own(m,s):
    if not s or s["StackName"]!=m["name"] or {"Key":"LabToken","Value":m["token"]} not in s.get("Tags",[]) or not s["StackId"].split(":")[4]==m["account"]:raise Stop("Stack ownership mismatch.")
def wait_stack(m,delete=False):
    end=time.monotonic()+(1200 if delete else 720)
    while time.monotonic()<end:
        s=describe(m)
        if s is None:
            if delete:return {"StackStatus":"DELETE_COMPLETE","observation":"Stack no longer exists"}
        else:
            own(m,s);st=s["StackStatus"];print("Stack",st,flush=True)
            if delete and st=="DELETE_COMPLETE":return s
            if not delete and st=="CREATE_COMPLETE":return s
            if st.endswith("FAILED") or "ROLLBACK" in st and not delete:raise Stop(f"Stack {st}: {s.get('StackStatusReason','inspect stack events')}")
        time.sleep(10)
    raise Stop("Stack waiter timed out; run cleanup.")
def cleanup(m):
    if account()!=m["account"]:raise Stop("Wrong account; no deletion.")
    s=describe(m)
    if s is None:
        # If creation response was lost, don't declare absence on an ambiguous immediate read.
        if not m.get("id") and time.time()-m.get("start_epoch",0)<120:
            time.sleep(30);s=describe(m)
        if s is None:
            m["deleted_at"]=now();save(m);return {"StackStatus":"DELETE_COMPLETE","observation":"Stack not found"}
    own(m,s)
    if s["StackStatus"]=="DELETE_COMPLETE":
        m["deleted_at"]=now();save(m);return s
    m["id"]=s["StackId"];save(m)
    # Let any automatic creation rollback finish before issuing the delete.
    end=time.monotonic()+360
    while s["StackStatus"]=="ROLLBACK_IN_PROGRESS" and time.monotonic()<end:
        time.sleep(10);s=describe(m)
        if s is None:
            m["deleted_at"]=now();save(m);return {"StackStatus":"DELETE_COMPLETE","observation":"Stack no longer exists"}
        own(m,s)
    if s["StackStatus"]!="DELETE_IN_PROGRESS":aws("cloudformation","delete-stack","--stack-name",m["id"])
    res=wait_stack(m,delete=True);m["deleted_at"]=now();save(m);return res
def console_result(raw,token):
    # AWS CLI typically returns decoded text; support Base64 as well.
    data=raw or ""
    if "P3_RESULT" not in data:
        try:data=base64.b64decode(data,validate=True).decode("utf8","replace")
        except Exception:pass
    for line in reversed(data.splitlines()):
        if "P3_RESULT " not in line:continue
        part=line.split("P3_RESULT ",1)[1]
        try:
            v=json.JSONDecoder().raw_decode(part)[0]
            if isinstance(v,dict) and v.get("challenge")==token:return v
        except (ValueError,TypeError):pass
    return None
def boot(m,o):
    end=time.monotonic()+360
    while time.monotonic()<end:
        try:
            v=aws("ec2","get-console-output","--instance-id",o["Instance"],"--latest")
            result=console_result(v.get("Output"),m["token"])
            if result:
                if result.get("error"):raise Stop("EC2 publish failure: "+result["error"])
                if result.get("message_id"):return {"timestamp":v.get("Timestamp"),"result":result}
        except Stop as ex:
            if "EC2 publish failure" in str(ex):raise
            print(str(ex)[:300],flush=True)
        print("Waiting for EC2 console publish receipt...",flush=True);time.sleep(12)
    raise Stop("EC2 console receipt not observed.")
def delivery(m,o,published):
    end=time.monotonic()+90
    while time.monotonic()<end:
        q=aws("sqs","receive-message","--queue-url",o["Queue"],"--max-number-of-messages","10","--wait-time-seconds","10")
        for message in q.get("Messages",[]):
            try:
                envelope=json.loads(message["Body"]);payload=json.loads(envelope["Message"])
                if (envelope.get("TopicArn")==o["Topic"] and envelope.get("MessageId")==published["message_id"] and payload.get("challenge")==m["token"] and payload.get("classification")=="SYNTHETIC_DEMO_ONLY" and payload.get("report_status")=="READY"):
                    aws("sqs","delete-message","--queue-url",o["Queue"],"--receipt-handle",message["ReceiptHandle"])
                    return {"sqs_message_id":message["MessageId"],"sns_message_id":envelope["MessageId"],"topic_arn":envelope["TopicArn"],"sns_timestamp":envelope.get("Timestamp"),"payload":payload}
            except (ValueError,KeyError,TypeError):pass
    raise Stop("Matching SNS message not observed in audit queue.")
def negative(m,o):
    try:
        # CloudShell is outside the newly created, isolated VPC. Synthetic data only.
        response=aws("sns","publish","--topic-arn",o["Topic"],"--message",j({"classification":"SYNTHETIC_NEGATIVE_TEST","challenge":m["token"]}))
        return {"denied":False,"unexpected_response":response}
    except Stop as exc:
        msg=str(exc);denied=bool(re.search(r"AuthorizationError|AccessDenied|not authorized|explicit deny",msg,re.I))
        return {"denied":denied,"error":msg}
def principal_matches(statement,kind,value):
    p=statement.get("Principal",{})
    return isinstance(p,dict) and p.get(kind) in (value,[value])
def one_https_source(g,src):
    x=g["IpPermissions"]
    return len(x)==1 and x[0]["IpProtocol"]=="tcp" and x[0]["FromPort"]==x[0]["ToPort"]==443 and {t["GroupId"] for t in x[0]["UserIdGroupPairs"]}=={src} and not(x[0].get("IpRanges") or x[0].get("Ipv6Ranges") or x[0].get("PrefixListIds"))
def collect(o,pub,d,neg):
    i=aws("ec2","describe-instances","--instance-ids",o["Instance"])["Reservations"][0]["Instances"][0]
    sub=aws("ec2","describe-subnets","--subnet-ids",o["Subnet"])["Subnets"][0]
    ep=aws("ec2","describe-vpc-endpoints","--vpc-endpoint-ids",o["Endpoint"])["VpcEndpoints"][0]
    enis=aws("ec2","describe-network-interfaces","--network-interface-ids",*ep["NetworkInterfaceIds"])["NetworkInterfaces"]
    rt=aws("ec2","describe-route-tables","--route-table-ids",o["RouteTable"])["RouteTables"][0]
    igw=aws("ec2","describe-internet-gateways","--filters","Name=attachment.vpc-id,Values="+o["Vpc"])["InternetGateways"]
    nat=aws("ec2","describe-nat-gateways","--filter","Name=vpc-id,Values="+o["Vpc"])["NatGateways"]
    sg={x["GroupId"]:x for x in aws("ec2","describe-security-groups","--group-ids",o["PublisherSG"],o["EndpointSG"])["SecurityGroups"]}
    cr=aws("ec2","describe-instance-credit-specifications","--instance-ids",o["Instance"])["InstanceCreditSpecifications"][0]
    volumes=aws("ec2","describe-volumes","--volume-ids",*[b["Ebs"]["VolumeId"] for b in i["BlockDeviceMappings"]])["Volumes"]
    attrs=aws("sns","get-topic-attributes","--topic-arn",o["Topic"])["Attributes"]
    keys=aws("kms","describe-key","--key-id",attrs["KmsMasterKeyId"])["KeyMetadata"] if attrs.get("KmsMasterKeyId") else {}
    alias_key=aws("kms","describe-key","--key-id","alias/aws/sns")["KeyMetadata"]
    sq=aws("sqs","get-queue-attributes","--queue-url",o["Queue"],"--attribute-names","All")["Attributes"]
    subs=aws("sns","list-subscriptions-by-topic","--topic-arn",o["Topic"])["Subscriptions"]
    tp=json.loads(attrs.get("Policy","{}"));qp=json.loads(sq.get("Policy","{}"));epp=json.loads(ep.get("PolicyDocument","{}"))
    ips={v["PrivateIpAddress"] for n in enis for v in n.get("PrivateIpAddresses",[])}
    dns=set(pub["result"].get("dns_addresses",[]))
    checks={
        "CloudFormation VPC and one private subnet":i["VpcId"]==o["Vpc"]==sub["VpcId"]==ep["VpcId"] and i["SubnetId"]==o["Subnet"] and sub["MapPublicIpOnLaunch"] is False,
        "No public IP or internet/NAT gateway; subnet routes only local":not i.get("PublicIpAddress") and all(not x.get("Association",{}).get("PublicIp") for x in i["NetworkInterfaces"]) and not igw and not [x for x in nat if x["State"]!="deleted"] and any(a.get("SubnetId")==o["Subnet"] for a in rt["Associations"]) and bool(rt["Routes"]) and all(x.get("GatewayId")=="local" for x in rt["Routes"]),
        "SNS interface endpoint available, private DNS enabled":ep["State"]=="available" and ep["VpcEndpointType"]=="Interface" and ep["ServiceName"]==f"com.amazonaws.{REGION}.sns" and ep["PrivateDnsEnabled"] is True and ep["SubnetIds"]==[o["Subnet"]],
        "SNS hostname resolves to endpoint ENI private addresses":pub["result"]["hostname"]==f"sns.{REGION}.amazonaws.com" and bool(dns) and dns.issubset(ips),
        "No instance inbound; endpoint HTTPS only from publisher SG":not sg[o["PublisherSG"]]["IpPermissions"] and one_https_source(sg[o["EndpointSG"]],o["PublisherSG"]) and {g["GroupId"] for g in i["SecurityGroups"]}=={o["PublisherSG"]} and {g["GroupId"] for g in ep["Groups"]}=={o["EndpointSG"]},
        "Endpoint policy restricted to publisher and topic":len(epp.get("Statement",[]))==1 and any(x.get("Effect")=="Allow" and principal_matches(x,"AWS",o["PublisherRole"]) and x.get("Action") in ("sns:Publish",["sns:Publish"]) and x.get("Resource") in (o["Topic"],[o["Topic"]]) for x in epp["Statement"]),
        "Topic policy denies publish outside exact source endpoint":any(x.get("Effect")=="Deny" and x.get("Action") in ("sns:Publish",["sns:Publish"]) and x.get("Condition",{}).get("StringNotEquals",{}).get("aws:sourceVpce")==o["Endpoint"] for x in tp.get("Statement",[])),
        "SNS AWS-managed KMS encryption enabled":keys.get("KeyManager")=="AWS" and keys.get("KeyState")=="Enabled" and keys.get("Arn")==alias_key.get("Arn"),
        "SQS encryption and exact SNS source policy":sq.get("SqsManagedSseEnabled")=="true" and any(x.get("Effect")=="Allow" and principal_matches(x,"Service","sns.amazonaws.com") and x.get("Condition",{}).get("ArnEquals",{}).get("aws:SourceArn")==o["Topic"] for x in qp.get("Statement",[])),
        "Confirmed SNS subscription to exact queue":any(x["Protocol"]=="sqs" and x["Endpoint"]==o["QueueArn"] and x["SubscriptionArn"].startswith("arn:") for x in subs),
        "Micro instance, IMDSv2, standard CPU credits, encrypted disposable disk":i["InstanceType"]=="t3.micro" and i["MetadataOptions"]["HttpTokens"]=="required" and cr["CpuCredits"]=="standard" and len(volumes)==1 and all(v["Encrypted"] and v["VolumeType"]=="gp3" and v["Size"]<=10 for v in volumes) and all(b["Ebs"]["DeleteOnTermination"] for b in i["BlockDeviceMappings"]),
        "Real private SNS publish and matching SQS delivery":d["sns_message_id"]==pub["result"]["message_id"] and d["topic_arn"]==o["Topic"],
        "Public-path publish negative control denied":neg["denied"] is True,
    }
    # Exclude unrelated data and credentials. No instance user data or queue receipt handles.
    return {"checks":checks,"outputs":o,"publisher_console":pub,"delivery":d,"negative_control":neg,"instance":{"id":i["InstanceId"],"private_ip":i["PrivateIpAddress"],"public_ip":i.get("PublicIpAddress"),"type":i["InstanceType"],"vpc":i["VpcId"],"metadata":i["MetadataOptions"],"disks":i["BlockDeviceMappings"],"cpu_mode":cr},"endpoint":ep,"endpoint_ipv4":sorted(ips),"subnet":sub,"route_table":rt,"internet_gateways":igw,"nat_gateways":nat,"groups":list(sg.values()),"volumes":volumes,"topic_attributes":attrs,"queue_attributes":sq,"subscriptions":subs}
def package(m,e):
    e.update(student="QuietPreview lab user",project="Publishing Amazon SNS Messages Privately",region=REGION,collected_at=now(),cleanup_confirmed=bool(m.get("deleted_at")))
    good=bool(e.get("checks")) and all(e["checks"].values()) and e["cleanup_confirmed"] and not e.get("error")
    e=json.loads(json.dumps(e,default=str).replace(m["account"],"<ACCOUNT_ID>"))
    name="QuietPreview_VERIFIED.zip" if good else "QuietPreview_DIAGNOSTICS.zip"
    report="# Publishing Amazon SNS Messages Privately\n**Student:** QuietPreview lab user\n\n"+("LIVE VERIFICATION PASSED; lab stack deletion confirmed." if good else "INCOMPLETE — do not submit as completed live work.")+"\n\n## Acceptance checks\n"
    report+="\n".join("- "+k+": "+("PASS" if v else "FAIL") for k,v in e.get("checks",{}).items())
    report+="\n\n## Scope and limitations\nOnly synthetic report-ready metadata was published. The encrypted SQS audit subscriber demonstrates real SNS delivery, not a real patient portal, report storage system or mobile push notification. No real patient data was handled; regulatory compliance was not assessed. The design uses one AZ for budget, not production high availability. A denial outside the VPC is supported by the endpoint-specific topic policy; the CloudShell caller may also lack IAM permissions. SNS is at-least-once; retries may generate duplicate notices, so production receivers need idempotency. The AWS-managed shared encryption key is not deleted. Actual bill and credit consumption are not inferred from estimates.\n"
    if e.get("error"):report+="\nError: "+e["error"]+"\n"
    results=BASE/"results"/m["token"];results.mkdir(parents=True,exist_ok=True)
    path=results/name
    with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("REPORT.md",report);z.writestr("aws-observations.json",json.dumps(e,indent=2))
        for p in ("project3-stack.json","publisher.py","run_project3.py","build_template.py","ARCHITECTURE.md","SCREENSHOT_CHECKLIST.txt"):z.write(BASE/p,p)
    print("Saved",path,flush=True)
    return good
def run():
    if STATE.exists() and not json.loads(STATE.read_text()).get("deleted_at"):raise Stop("An earlier lab is unclosed. Run cleanup before another.")
    if json.loads(TEMPLATE.read_text())!=build():raise Stop("Template differs from reviewed builder.")
    a,p,cfg=preflight()
    print("One eligible t3.micro, one SNS interface endpoint in one AZ, one encrypted root volume, SNS and SQS; no internet gateway/NAT/public IP, no paid upgrade. The lab consumes credits for actual usage until deletion. Only synthetic data.")
    if input("Type RUN PROJECT 3 LAB to proceed: ").strip()!="RUN PROJECT 3 LAB":raise Stop("Cancelled.")
    gate()
    token=uuid.uuid4().hex;m={"account":a,"token":token,"name":"p3-lab-"+token[:12],"started":now(),"start_epoch":time.time()}
    save(m);e={"checks":{},"free_plan_before":p}
    try:
        aws("cloudformation","validate-template","--template-body","file://"+str(TEMPLATE))
        cfg["Challenge"]=token
        r=aws("cloudformation","create-stack","--stack-name",m["name"],"--template-body","file://"+str(TEMPLATE),"--parameters",j([{"ParameterKey":k,"ParameterValue":v} for k,v in cfg.items()]),"--capabilities","CAPABILITY_IAM","--tags",j([{"Key":"LabToken","Value":token},{"Key":"Project","Value":"QuietPreview-Private-SNS"}]),"--timeout-in-minutes","12")
        m["id"]=r["StackId"];save(m)
        stack=wait_stack(m);o={v["OutputKey"]:v["OutputValue"] for v in stack["Outputs"]};e["stack_status"]=stack["StackStatus"];e["stack_outputs"]=o
        pub=boot(m,o);e["publisher_console"]=pub
        d=delivery(m,o,pub["result"]);e["delivery"]=d
        n=negative(m,o);e["negative_control"]=n
        e.update(collect(o,pub,d,n))
    except (Exception,KeyboardInterrupt) as exc:
        e["error"]=str(exc) or type(exc).__name__
        print("Lab verification stopped:",e["error"],flush=True)
        try:e["stack_events"]=[{"LogicalResourceId":x.get("LogicalResourceId"),"ResourceStatus":x.get("ResourceStatus"),"ResourceStatusReason":x.get("ResourceStatusReason")} for x in aws("cloudformation","describe-stack-events","--stack-name",m.get("id",m["name"])).get("StackEvents",[])[:40]]
        except Exception:pass
    finally:
        try:
            result=cleanup(m);e["cleanup"]={"status":result["StackStatus"],"confirmed_at":m["deleted_at"]}
        except (Exception,KeyboardInterrupt) as exc:
            e["error"]=(e.get("error","")+"; CLEANUP UNCONFIRMED: "+str(exc)).strip("; ");print("IMPORTANT: run python3 run_project3.py cleanup immediately.",flush=True)
        try:e["free_plan_after"]=gate()
        except Exception as exc:e["post_cleanup_credit_observation_error"]=str(exc)
        good=package(m,e)
    if not good:raise Stop("Verification incomplete. Retain diagnostics and finish cleanup; no submission was certified.")
def main():
    ap=argparse.ArgumentParser();ap.add_argument("command",choices=["preflight","run","cleanup"]);args=ap.parse_args()
    try:
        if args.command=="preflight":preflight()
        elif args.command=="run":run()
        else:
            if not STATE.exists():raise Stop("No local lab state.")
            m=json.loads(STATE.read_text());print(json.dumps(cleanup(m),default=str,indent=2))
    except (Stop,subprocess.TimeoutExpired,KeyboardInterrupt,ValueError,KeyError) as ex:
        print("STOP:",str(ex),file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
