import base64,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import run_project3 as r
from build_template import build
class Tests(unittest.TestCase):
    def test_template_consistency(self):
        t=build()
        self.assertEqual(t,json.loads(r.TEMPLATE.read_text()))
        res=t["Resources"]
        self.assertEqual(sum(v["Type"]=="AWS::EC2::Instance" for v in res.values()),1)
        self.assertEqual(sum(v["Type"]=="AWS::EC2::VPCEndpoint" for v in res.values()),1)
        self.assertFalse(any(v["Type"] in ("AWS::EC2::InternetGateway","AWS::EC2::NatGateway","AWS::EC2::EIP") for v in res.values()))
        i=res["Publisher"]["Properties"];self.assertEqual("t3.micro",i["InstanceType"])
        self.assertFalse(i["NetworkInterfaces"][0]["AssociatePublicIpAddress"])
        self.assertTrue(i["BlockDeviceMappings"][0]["Ebs"]["Encrypted"])
        self.assertEqual("required",i["MetadataOptions"]["HttpTokens"])
        self.assertNotIn("SecurityGroupIngress",res["PublisherSG"]["Properties"])
        self.assertTrue(res["Endpoint"]["Properties"]["PrivateDnsEnabled"])
        self.assertEqual("alias/aws/sns",res["Topic"]["Properties"]["KmsMasterKeyId"])
        self.assertTrue(res["Queue"]["Properties"]["SqsManagedSseEnabled"])
        stmts=res["TopicPolicy"]["Properties"]["PolicyDocument"]["Statement"]
        self.assertEqual({"Ref":"Endpoint"},stmts[0]["Condition"]["StringNotEquals"]["aws:sourceVpce"])
        self.assertEqual("Deny",stmts[0]["Effect"])
        self.assertEqual("sns:Publish",res["Endpoint"]["Properties"]["PolicyDocument"]["Statement"][0]["Action"])
        self.assertEqual("alias/aws/sns",res["PublisherRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"][1]["Condition"]["ForAnyValue:StringEquals"]["kms:ResourceAliases"])
    def test_gate(self):
        p={"accountPlanType":"FREE","accountPlanStatus":"ACTIVE","accountPlanRemainingCredits":{"amount":100,"unit":"USD"}}
        with patch.object(r,"aws",return_value=p):self.assertEqual(r.gate(),p)
        for change in [{"accountPlanType":"PAID"},{"accountPlanStatus":"EXPIRED"},{"accountPlanRemainingCredits":{"amount":4.99,"unit":"USD"}},{"accountPlanRemainingCredits":{"amount":100,"unit":"INR"}}]:
            with patch.object(r,"aws",return_value={**p,**change}):
                with self.assertRaises(r.Stop):r.gate()
    def test_console_parse(self):
        msg={"challenge":"test","message_id":"m","dns_addresses":["10.93.1.1"]}
        raw="boot\nP3_RESULT "+json.dumps(msg)+"\n"
        self.assertEqual(r.console_result(raw,"test"),msg)
        self.assertEqual(r.console_result(base64.b64encode(raw.encode()).decode(),"test"),msg)
        self.assertIsNone(r.console_result(raw,"other"))
        self.assertIsNone(r.console_result("P3_RESULT broken","test"))
    def test_delivery_requires_matching_message(self):
        token="t";topic="arn:sample";payload={"classification":"SYNTHETIC_DEMO_ONLY","report_status":"READY","challenge":token}
        def make(mid):
            return {"MessageId":"sqs"+mid,"ReceiptHandle":"secret"+mid,"Body":json.dumps({"TopicArn":topic,"MessageId":mid,"Message":json.dumps(payload)})}
        with patch.object(r,"aws",side_effect=[{"Messages":[make("wrong"),make("right")]},{}]) as a:
            evidence=r.delivery({"token":token},{"Queue":"queue","Topic":topic},{"message_id":"right"})
            self.assertEqual("right",evidence["sns_message_id"])
            self.assertNotIn("ReceiptHandle",evidence)
            self.assertEqual(a.call_args.args[-1],"secretright")
    def test_negative_control(self):
        for error,expected in [("AuthorizationError",True),("AccessDeniedException",True),("network timeout",False)]:
            with patch.object(r,"aws",side_effect=r.Stop(error)):
                self.assertEqual(expected,r.negative({"token":"t"},{"Topic":"topic"})["denied"])
        with patch.object(r,"aws",return_value={"MessageId":"x"}):
            self.assertFalse(r.negative({"token":"t"},{"Topic":"topic"})["denied"])
    def test_ownership(self):
        m={"name":"mine","account":"123","token":"token"}
        s={"StackName":"mine","StackId":"arn:aws:cloudformation:us-east-1:123:stack/mine/id","Tags":[{"Key":"LabToken","Value":"token"}]}
        r.own(m,s)
        with self.assertRaises(r.Stop):r.own(m,{**s,"Tags":[]})
        with patch.object(r,"account",return_value="456"),patch.object(r,"aws") as a:
            with self.assertRaises(r.Stop):r.cleanup(m)
            a.assert_not_called()
    def test_report_never_certifies_failed_or_unclosed(self):
        with tempfile.TemporaryDirectory() as d,patch.object(r,"BASE",Path(d)):
            for f in ("project3-stack.json","publisher.py","run_project3.py","build_template.py","ARCHITECTURE.md","SCREENSHOT_CHECKLIST.txt"):(Path(d)/f).write_text("test fixture")
            for i,m,e,expected in [(1,{"deleted_at":None},{"checks":{"test":True}},False),(2,{"deleted_at":"now"},{"checks":{"test":False}},False),(3,{"deleted_at":"now"},{"checks":{"test":True},"error":"failed"},False),(4,{"deleted_at":"now"},{"checks":{"test":True}},True)]:
                m.update(account="123456789012",token=str(i))
                self.assertEqual(r.package(m,e),expected)
                files=list((Path(d)/"results"/str(i)).glob("*.zip"))
                self.assertEqual(len(files),1)
                self.assertEqual("_VERIFIED.zip" in files[0].name,expected)
if __name__=="__main__":unittest.main()
