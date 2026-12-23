# QuietPreview
**See what someone next to you could read on your locked phone.**

A bank can deliver an alert privately and still show your balance to everyone at the table. QuietPreview lets developers, designers and students try draft notifications on a simulated lock screen before sending them.

## Try it offline
Download the source ZIP, extract it and open **index.html** in a browser. No account, installation, AWS setup or internet connection is required for the preview.

1. Choose **Delivery**. Notice the street address and delivery code.
2. Select **Discreet**. The sender remains visible, while the title and body become generic.
3. Edit the draft using imaginary data. Review the flagged fields. Copy or download the generic wording for your own notification template.

The app applies eight groups of English patterns locally. It never sends a push notification. No analytics, external assets or application storage are used. Only the fixed replacement title and message enter the export. Names, indirect clues and non-English text may go undetected. Always check urgency and meaning before replacing the original. The phone is an illustration and actual devices vary.

## Optional AWS demonstration
The separate lab in [aws](aws/ARCHITECTURE.md) explores the transport side of notification privacy. No draft flows from this page to AWS. An isolated EC2 instance sends synthetic metadata through an SNS interface endpoint to an encrypted topic and SQS receiver. The runner checks delivery, tests a denied external publish and attempts cleanup. Live AWS deployment remains unverified.

In an authorized AWS CloudShell session in us-east-1, run these commands from the extracted repository root only if you accept potential usage costs.

    cd aws
    python3 run_project3.py preflight
    python3 run_project3.py run

The lab requires an active FREE plan with at least USD 5 available and permissions for CloudFormation, IAM roles and pass-role, EC2 networking and instances, SNS, SQS, KMS reads, STS and Free Tier. The balance check is no spending cap. EC2, EBS, endpoint hours and requests can consume credits. Keep the session open. If interrupted, run **python3 run_project3.py cleanup** in the same directory and verify deletion of the stack, endpoint, disk and instance. Keep state and results private. No production healthcare use or compliance certification is implied.

## Tests
Run from the repository root. The first command exercises the actual app script with a minimal simulated DOM. The second runs offline AWS runner tests with mocks. The final three commands set up and run the optional Chromium tests at three viewport widths.

    node test_logic.cjs
    (cd aws && python3 -m unittest -v test_runner)
    python3 -m pip install playwright
    python3 -m playwright install chromium
    python3 test_ui.py

## Contribute
Suggest a missing pattern or a clearer replacement using fictional examples only. Include a case that should trigger the rule and one that should stay unflagged. Never post private notifications, screenshots with real data or cloud credentials.

Created by Tamanash Chakraborty.
