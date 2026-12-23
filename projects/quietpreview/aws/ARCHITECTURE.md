# Publishing Amazon SNS Messages Privately
**Student:** QuietPreview lab user

## Objective and healthcare scenario
A hospital needs to tell a patient when a report is ready without sharing sensitive medical information through notifications or over a public publishing path. This lab tests the secure private publishing path using only synthetic data. The notification carries a status, schema, random lab challenge and a generic sign-in instruction. It contains no patient name, identifier, diagnosis, report link, medical data, or credentials.

## Lab architecture
```text
CloudFormation stack (one AZ, us-east-1)
+---------------- VPC: 10.93.0.0/16 ----------------+
| Private subnet 10.93.1.0/24                       |
| Local-only route table | No IGW, NAT, public IP    |
|                                                   |
| t3.micro AL2023 EC2                               |
| Encrypted gp3 root; IMDSv2; no inbound rules      |
| IAM role: scoped publish to lab topic             |
|         | HTTPS:443 via SNS regional private DNS |
|         v                                         |
| SNS interface VPC endpoint (AWS PrivateLink)       |
| SG: HTTPS from publisher SG only                  |
| Policy: exact publisher role / topic              |
+---------|-----------------------------------------+
          v (AWS private service network)
     SNS standard topic, KMS SSE (alias/aws/sns)
     Policy denies publish outside this VPCE
          |
          v (SNS managed integration)
     SQS standard audit queue, SSE-SQS
     Queue policy permits delivery from exact topic
          |
          v
     Authorized operator verification (CloudShell)
```
The absence of an internet or NAT gateway, no public instance IP, interface endpoint and regional private DNS provide an isolated publishing network path. EC2 uses instance-profile credentials from IMDSv2; the SNS API uses HTTPS and SigV4. The endpoint authorizes only the lab publisher IAM role and exact topic; the topic imposes a deny outside that VPC endpoint. The KMS role permissions are conditioned on the AWS-owned SNS alias and SNS ViaService in the same account/region. SNS delegates encrypted message delivery to the authorized queue using a queue policy limited to the source topic and account. SQS is used as a reproducible authorized application receiver; the receiving CloudShell API is a different path from publishing and is not claimed to be private. No external client can reach the private publisher directly. 

## Proposed production application (not deployed)
Authenticate patients using an enterprise identity service, enforce per-patient access at the backend, and use private, encrypted report storage with explicit authorization, key management, audit logs, retention and deletion controls. A report-processing service can publish a generic report-ready event over a private SNS endpoint. A trusted consumer can map events to authorized recipients and send opt-in generic mobile push notifications; a patient must authenticate again to retrieve the report. Never include medical details in a push message. Implement access revocation, idempotency, monitoring, incident response and multi-AZ redundancy separately. Healthcare regulatory requirements must be assessed with appropriate security, privacy and legal specialists. No production system or compliance certification is claimed here.

## Acceptance tests
1. CloudFormation reaches CREATE_COMPLETE and returns actual resource identifiers.
2. AWS APIs confirm the instance is private, the route table is local-only, and no internet/NAT gateway is attached.
3. SNS interface endpoint is available and its private DNS is enabled; the EC2 console receipt records DNS addresses that match the endpoint's ENI private addresses.
4. SNS Publish returns a real MessageId over HTTPS and the intended SQS receiver delivers the matching SNS envelope and synthetic challenge.
5. A synthetic Publish attempt outside the new VPC is denied; inspect topic policy to independently corroborate the deny. The invoking identity might also lack publish permission, so the negative observation alone does not prove the policy reason.
6. Inspect actual topic/queue encryption, IAM/endpoint/queue policy, firewall rules, IMDSv2, standard CPU credits and encrypted root disk.
7. Delete the stack and confirm it is gone. All observations come from actual AWS APIs; local code tests are not live AWS evidence.

## References
- Private SNS publish: https://docs.aws.amazon.com/sns/latest/dg/sns-vpc-create-endpoint.html
- SNS access policies: https://docs.aws.amazon.com/sns/latest/dg/sns-access-policy-use-cases.html
- SNS server-side encryption: https://docs.aws.amazon.com/sns/latest/dg/sns-server-side-encryption.html
- Restrict KMS keys by alias: https://docs.aws.amazon.com/kms/latest/developerguide/alias-authorization.html
- SNS to SQS subscription: https://docs.aws.amazon.com/sns/latest/dg/subscribe-sqs-queue-to-sns-topic.html
- AWS PrivateLink pricing: https://aws.amazon.com/privatelink/pricing/
