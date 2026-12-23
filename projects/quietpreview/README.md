# QuietPreview

[**Open the live preview ↗**](https://quietpreview-tamanash.forgivingitem256.chatgpt.site) · [View the app source](index.html) · [Explore the AWS lab](aws/ARCHITECTURE.md)

Preview a draft notification on a simulated lock screen. See which details a bystander might learn, then compare a generic version you can copy or export.

## Try the delivery example

| Original · Parcel Post | Discreet · Parcel Post |
| --- | --- |
| **Delivery arriving**<br>Your order is on its way to 42 Example Street. Delivery code 592816. | **New update**<br>Open the app to view your update. |

1. Open the preview and choose **Delivery**. Check the location and access code warnings.
2. Switch between **Original** and **Discreet**. Notice that the app name stays visible.
3. Edit a field using fictional details. The preview returns to the original so you can review your changes.
4. Use **Copy title & message** or **Save JSON** to export only the generic replacement.

## Use it offline

[Download index.html](https://raw.githubusercontent.com/Tamanash-009/Tamanash-009/main/projects/quietpreview/index.html) using **Save As** and open it in a browser. The preview works without an account, AWS setup or a network connection after download.

## How the checks work

The app applies eight groups of English patterns locally. It never sends a push notification. No analytics, external assets or application storage are used. Only the fixed replacement title and message enter the export. Names, indirect clues and non-English text may go undetected. Always check urgency and meaning before replacing the original. The phone is an illustration and actual devices vary.

## Optional AWS demonstration
The separate lab in [aws](aws/ARCHITECTURE.md) explores the transport side of notification privacy. No draft flows from this page to AWS. An isolated EC2 instance sends synthetic metadata through an SNS interface endpoint to an encrypted topic and SQS receiver. The runner checks delivery, tests a denied external publish and attempts cleanup. Live AWS deployment remains unverified.

In an authorized AWS CloudShell session in us-east-1, run these commands from the `projects/quietpreview` directory only if you accept potential usage costs.

    cd aws
    python3 run_project3.py preflight
    python3 run_project3.py run

The lab requires an active FREE plan with at least USD 5 available and permissions for CloudFormation, IAM roles and pass-role, EC2 networking and instances, SNS, SQS, KMS reads, STS and Free Tier. The balance check is no spending cap. EC2, EBS, endpoint hours and requests can consume credits. Keep the session open. If interrupted, run **python3 run_project3.py cleanup** in the same directory and verify deletion of the stack, endpoint, disk and instance. Keep state and results private. No production healthcare use or compliance certification is implied.

## Tests
Run from `projects/quietpreview`. The first command exercises the actual app script with a minimal simulated DOM. The second runs offline AWS runner tests with mocks. The final three commands set up and run the optional Chromium tests at three viewport widths.

    node test_logic.cjs
    (cd aws && python3 -m unittest -v test_runner)
    python3 -m pip install playwright
    python3 -m playwright install chromium
    python3 test_ui.py

## Contribute
Suggest a missing pattern or a clearer replacement using fictional examples only. Include a case that should trigger the rule and one that should stay unflagged. Never post private notifications, screenshots with real data or cloud credentials.

Created by Tamanash Chakraborty.
