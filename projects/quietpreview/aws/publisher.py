"""EC2 boot program; no external dependencies or package installation."""
import json, os, socket, subprocess, time
from pathlib import Path
REGION = "${AWS::Region}"
TOPIC = "${Topic}"
TOKEN = "${Challenge}"
HOST = "sns." + REGION + ".amazonaws.com"
payload = {"schema":"report-ready-v1","classification":"SYNTHETIC_DEMO_ONLY","report_status":"READY","challenge":TOKEN,"notice":"Open the app to view your update."}
os.makedirs("/opt/private-sns-lab", mode=0o700, exist_ok=True)
p = Path("/opt/private-sns-lab/report-notification.json")
p.write_text(json.dumps(payload))
p.chmod(0o600)
def emit(value):
    line = "P3_RESULT " + json.dumps(value, separators=(",", ":"))
    print(line, flush=True)
    with open("/dev/console", "w") as c:
        c.write(line + "\n")
for attempt in range(1, 13):
    try:
        addresses = sorted({x[4][0] for x in socket.getaddrinfo(HOST, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)})
        if not addresses:
            raise RuntimeError("SNS DNS did not return IPv4 addresses")
        proc = subprocess.run(["aws","sns","publish","--topic-arn",TOPIC,"--message","file://"+str(p),"--region",REGION,"--endpoint-url","https://"+HOST,"--output","json","--no-cli-pager","--cli-connect-timeout","5","--cli-read-timeout","10"], capture_output=True, text=True, timeout=25, env={**os.environ,"AWS_MAX_ATTEMPTS":"1","AWS_RETRY_MODE":"standard","AWS_PAGER":""})
        if proc.returncode:
            raise RuntimeError(proc.stderr.strip()[:400])
        result = json.loads(proc.stdout)
        emit({"challenge":TOKEN,"message_id":result["MessageId"],"hostname":HOST,"dns_addresses":addresses,"attempt":attempt})
        break
    except Exception as e:
        print("P3 attempt", attempt, str(e)[:400], flush=True)
        if attempt == 12:
            emit({"challenge":TOKEN,"error":str(e)[:400],"attempt":attempt})
        else:
            time.sleep(10)
