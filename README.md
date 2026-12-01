# AfterLife (Digital Vault)
We all have a digital life, but no one has a digital exit strategy. Building AfterLife: the first smart app that protects your privacy and passes on your digital legacy so you can 'log out' on your own terms.

## 📌 Project Goal:
To engineer a centralized, highly secure web-based ecosystem that automates the inheritance of digital assets, preserves professional and emotional legacies through context-constrained AI-driven communication, and enforces robust security guardrails via inactivity-based background trigger matrices.

### 👀 Problem Statements:
This problem statement breaks down the core vulnerabilities of current systems, directly mapping each issue to a missing component in standard web architectures that our system layout resolves.
* **Lack of Digital Asset Management**
* **Difficulty for Family Members Accessing Accounts**
* **Privacy and Security Risks**
* **Absence of Secure Inheritance Mechanisms**
* **Loss of Emotional Memories and Communication**
* **Lack of Personalized Digital Legacy Solutions**
* **Inactivity Detection Challenges**
* **Need for a Centralized and User-Friendly Platform**
* **Vulnerability of Unencrypted Documents**

### 🔑 Key Features:
* **The Inactivity Tracking Switch:** Deploy an automated background loop that pings user profiles every 3–4 days and activates a 7-day grace period status if missed.
* **The Zero-Knowledge Credential Vault:** Secure account passwords and sensitive text records using browser-to-server cryptography before saving them to disk.
* **The Secure Document Locker:** Provide a web interface supporting the safe ingestion, storage, and isolation of multi-format binary payloads (PDF certificates, financial
records, and images).
* **The AI Digital Twin Persona Chatbot:** Formulate a conversational text portal for verified beneficiaries that restricts all topic outputs to the exact text history provided by the creator.
* **The Milestone Video Vault:** Construct a time-locked queue that calculates release dates using future system timestamps, securely holding data until the active calendar clock matches the release criteria.
* **The Consensus Verification Ring:** Enforce a double-verification rule requiring confirmation from both independent contacts before changing account state flags.
* **The Trusted Circle:** Invite contacts separately as beneficiaries, death witnesses, or both. Each role requires its own explicit acceptance. Assign credentials, memory capsules, and Legacy AI access in their respective sections. The Legacy AI workspace supports beneficiary-specific memory uploads and context.
* **Fail-Closed Witness Quorum:** Require at least two accepted witnesses to confirm death before inactivity-based release. Owners may increase the quorum; it is frozen when warning begins, and inactivity alone never releases assets. The local-only test mode can explicitly use one accepted witness for release-flow testing.

### 🛠️ Technologies Used:
* **Frontend:** HTML, CSS, JAvascript, React
* **Backend:** Python, Django Framework, AP scheduler
* **Database:** PostgreSQL 
* **Cryptography:** Fernet cryptography and APschedular

## Run locally

The React frontend and Django API run in separate terminals and use PostgreSQL. The following Windows setup is also suitable for a local teacher demo; it is not a production deployment.

### On another Windows laptop

Install Git, Python 3.12 or newer supported by Django 6.1, Node.js 20.19+ or 22.12+, and PostgreSQL. Clone the repository and work from its root:

```powershell
git clone https://github.com/AlinaNo0r/AfterLife.git
Set-Location .\AfterLife
```

Create a PostgreSQL role and database using pgAdmin or `psql` (choose a private password):

```sql
CREATE ROLE afterlife_user LOGIN PASSWORD 'replace-with-a-private-password';
CREATE DATABASE afterlife OWNER afterlife_user;
```

Create a Python environment, install backend dependencies, and make a local environment file:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r .\FYP\requirements.txt -r .\FYP\requirements-legacy-ai.txt
Copy-Item .\FYP\.env.example .\FYP\.env
```

Edit `FYP/.env` with the PostgreSQL role/password and generate unique values for `DJANGO_SECRET_KEY` and `FIELD_ENCRYPTION_KEY`:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep `.env` and both generated keys private. Back up `FIELD_ENCRYPTION_KEY` securely and do not change it after saving encrypted credentials. For nominee invitations and release notifications, configure `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (a provider app password, not an account password), and `DEFAULT_FROM_EMAIL` with an email account you control. Never commit these values or use them in screenshots.

Apply migrations and start the API in the first terminal:

```powershell
python .\FYP\manage.py migrate
python .\FYP\manage.py runserver 127.0.0.1:8000
```

In a second terminal from the project root, install frontend packages and start Vite:

```powershell
Set-Location .\frontend
npm ci
npm run dev
```

Open the frontend URL printed by Vite (usually `http://localhost:5173`) and create the owner account using **Sign up**. Vite proxies API requests to Django on port 8000. Keep both terminals running during the demo.

The sample environment enables local development and leaves the 10-second test timer off. To test release flow, set `ENABLE_TEST_RELEASE_TIMER=True` in `FYP/.env`, restart Django, then opt in from **Account settings**. Keep the timer and one-witness testing quorum restricted to disposable local demo data; never use them against production data.

Legacy AI additionally uses local Ollama. Install [Ollama for Windows](https://ollama.com/download/windows), start it, and download the configured model with `ollama pull qwen2.5:3b`. The first memory upload may also download the embedding model; internet access and additional disk space are needed.

Vault uploads are not served from a public media URL. Released capsules are downloaded through the authenticated beneficiary endpoint, which checks both the accepted beneficiary role and the capsule's release state.

### Test a beneficiary release locally

Use separate local owner, witness, and beneficiary accounts. After enabling the 10-second test timer in **Account settings**, set the witness quorum to **1** in **Trusted Circle** and ensure the witness accepts that role. Have the beneficiary accept their beneficiary role, then assign them credentials or Vault Items. After the owner is inactive for 10 seconds, wait another 10 seconds for the witness verification email, then use its link to confirm passing. Finally, sign in as the beneficiary to inspect released items. The owner can test without waiting for the normal inactivity period by adding this to `FYP/.env`:

```dotenv
AFTERLIFE_ENV=local
ENABLE_TEST_RELEASE_TIMER=True
```

This option works only while Django `DEBUG` is enabled. After applying migrations and restarting Django, open **Account settings** and choose **Use 10-second test timer**. The local scheduler checks every second, starts warning after 10 seconds without a check-in, and requests witness verification 10 seconds after warning begins. With that test timer enabled, **Trusted Circle** allows you to set the witness quorum to one; add a witness and have them accept the witness role before testing. A single accepted witness can then release all credentials and killswitch Vault Items assigned to accepted beneficiaries. The timer never releases items on its own, and scheduled/recurring Vault Items keep their own release dates. Use **Check in now** to reset a test cycle. Do not enable this option against production data; use disposable local test accounts because a confirmed release cannot be undone.

When testing is finished, uncheck the option in **Account settings** (or remove `ENABLE_TEST_RELEASE_TIMER` from `FYP/.env`) and restart Django. Switching back to a day-based timeout clears the saved test timer for that profile.

The beneficiary signs in with the invited email and their password, then opens the **Your released items** page. Released credentials and downloadable Vault Items are shown there; unreleased or differently assigned items stay inaccessible. The page also links to Legacy AI when the beneficiary has access.

### Legacy AI (prototype)

Legacy AI uses retrieval-augmented generation, not model fine-tuning. Owners can scope PDF, TXT, Markdown, or pasted memories to individual accepted beneficiaries, review a memory-coverage estimate, add relationship-specific context, and privately test a temporary preview before release. A local MiniLM embedding model indexes and searches memories; its model files are downloaded the first time the backend processes an upload.

Response generation uses Ollama on the same computer that runs Django. Install [Ollama for Windows](https://ollama.com/download/windows), open Ollama, then run this in PowerShell once:

```powershell
ollama pull qwen2.5:3b
```

The default model is `qwen2.5:3b` (about 1.9 GB to download); it can be changed with `LEGACY_OLLAMA_MODEL` in `FYP/.env`. Ollama's local API defaults to `http://127.0.0.1:11434` and can be overridden with `LEGACY_OLLAMA_URL`. No hosted AI API key or per-request provider payment is needed. The first model download requires internet; later inference runs locally. Reply speed and quality depend on the laptop, and small local models may produce less capable responses. Check the model's license before use or redistribution.

Selected memory excerpts, relationship/tone context, and messages—including owner preview questions—are processed by the local Ollama model after the owner enables processing; nominee chat additionally requires the beneficiary to accept the notice. Owner previews are temporary and are not saved to beneficiary chat history. Uploaded memory files/chunks and beneficiary chat transcripts are stored in the project's existing database/media storage and this feature does not encrypt them at rest; they are not exposed through a public media URL. The computer/server operator can access local files and database contents, so use only data that is appropriate for the demo and has the necessary consent. Withdrawing consent deletes the stored chat history in this application.

The progress display is a heuristic about the volume, topic coverage, and variety of saved memories; it is not a percentage of model training, a guarantee of personality accuracy, or a mental-health assessment. The model is instructed not to impersonate the deceased or invent personal memories, but small local models can still produce inaccurate replies; owners should review preview replies and the retrieved memory context. Legacy AI is a memorial-support tool, not the deceased person, a therapist, or crisis care. Chat is gated on accepted beneficiary access and the existing confirmed release state.

###  ⚙  Development Baseline
* **Processor Engine (CPU):** Minimum 2.0 GHz Quad-core processor (intel core i5, AMD ryzen 5)
* **System RAM:** 8GB or greater to acommodate the local web app and database server simultaneously
* **Persistent Storate Disk Allocation:** Min of 64GB of free storage workspace to hold system boundaries, temporary assets buffer and tracking tables dumps.


## 👥 Team Members & Acknowledgments
### The Team
* **Member 1 Alina Noor** - Reg No: 22-us-770-53 - Roll No: 22BSSE70753 - GitHub Profile: (https://github.com/AlinaNo0r)
* **Member 2 Saima Kousar** - Reg No: 22-us-770-56 - Roll No: 22BSSE70761 - GitHub Profile: (https://github.com/Engineer-Saima)
* **Member 2 Nayyab Khatoon** - Reg No: 22-us-770-54 - Roll No: 22BSSE70754 -  GitHub Profile: (https://github.com/Nayyab713)

### Supervisor
* **Supervisor Name** - Sir Kaleem Ullah

### Acknowledgments
* We express our gratitude to DEPARTMENT OF SOFTWARE ENGINEERING for providing the resources to conduct this project.
* Special thanks to our project supervisor and appreciation to our parents.
* We are also incredibly thankful to our group members and to everyone who assisted, reviewed, or supported us during the technical execution and successful compilation of this project proposal.
