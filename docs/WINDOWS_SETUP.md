# Windows demonstration setup

Use this mode to inspect CampusLink in a Windows browser. The Linux gateway has its own database and is managed separately. It supports admin sign-in, student and plan management, audit history, and local settings. Student sign-in requires an active Linux gateway binding. Windows demo accounts let you exercise the directory and plan forms, and the dashboard reports unavailable gateway traffic.

## 1. Install prerequisites and open the source

Install [Python](https://www.python.org/downloads/windows/) with the Python launcher or install manager. CampusLink supports Python 3.12 through 3.14. Windows 11 with Python 3.12 and 3.14 has been verified. VirtualBox is unnecessary for this mode. No minimum RAM or CPU has been measured for the preview. You need enough space for the virtual environment, SQLite data, and local TLS files.

For the HTTPS preview, supply a certificate for `localhost` from a local development CA you trust. The [certificate walkthrough](../INSTALLATION.md#windows-portal-preview) uses OpenSSL 3. Node.js is optional for checking JavaScript syntax.

Open PowerShell. Extract the source archive into a folder you own, or clone the project from GitHub. In the folder with `README.md` and `requirements.txt`, check the launcher and create a virtual environment:

If Git is installed, open PowerShell in the directory where you want the project and execute:

**Windows host — PowerShell**

```powershell
git clone https://github.com/Niket-Malik/campuslink.git campus-portal
Set-Location campus-portal
```

For a downloaded ZIP, extract it and open PowerShell in the extracted project folder instead. Confirm `Get-Item README.md,requirements.txt` lists both files.

**Windows host — PowerShell**

```powershell
py -3.14 --version
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Use `py -3.12` or `py -3.13` if that is what you installed. These commands use the virtual environment directly, so PowerShell activation is optional.

## 2. Initialize the database and create local demo accounts

Run once in the project folder:

**Windows host — PowerShell**

```powershell
New-Item -ItemType Directory -Force instance | Out-Null
if (-not (Test-Path 'instance/preview-secret.txt')) {
    .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))" |
        Set-Content -Encoding ascii 'instance/preview-secret.txt'
}
$env:PORTAL_OFFLINE = '1'
$env:PORTAL_DATABASE = Join-Path (Get-Location) 'instance/preview.sqlite'
$env:PORTAL_SECRET = (Get-Content 'instance/preview-secret.txt' -Raw).Trim()
$env:TRUST_LOCAL_PROXY = '0'
.\.venv\Scripts\python.exe -m campus.manage init
.\.venv\Scripts\python.exe -m campus.manage create-admin --username demo-admin --name 'Demo Administrator'
.\.venv\Scripts\python.exe -m campus.manage create-student --username demo-student --name 'Demo Student' --plan 1
```

When prompted, choose and confirm a local password of 12–72 UTF-8 bytes for each account. The CLI creates bcrypt password hashes and never prints a default password. The student is optional and appears in the admin directory. `init` adds two starter plans. The ignored `instance/` folder holds the preview database and signing secret. Keep these files local.

## 3. Set up local HTTPS

Follow the [localhost certificate steps](../INSTALLATION.md#windows-portal-preview) or copy your own trusted localhost certificate and private key to `instance/localhost.crt` and `instance/localhost.key`. A browser should trust the issuing certificate before you enter credentials.

## 4. Start, use, and stop

Run this block whenever you open a new PowerShell window. Start from the project root.

**Windows host — PowerShell**

```powershell
$env:PORTAL_OFFLINE = '1'
$env:PORTAL_DATABASE = Join-Path (Get-Location) 'instance/preview.sqlite'
$env:PORTAL_SECRET = (Get-Content 'instance/preview-secret.txt' -Raw).Trim()
$env:TRUST_LOCAL_PROXY = '0'
.\.venv\Scripts\python.exe -m flask --app campus:create_app run --host localhost --port 8443 --cert instance/localhost.crt --key instance/localhost.key --no-debugger --no-reload
```

Open [Administrator sign-in](https://localhost:8443/admin/login). Enter `demo-admin` and the password you chose. Try creating a plan, assigning it to Demo Student, and saving an operator note. Refresh to confirm the saved state. See the [user guide](USER_GUIDE.md) for each screen.

Press **Ctrl+C** in the server terminal to stop. Restart with the same command block. Keeping the same database and signing secret also preserves eligible authenticated sessions. To remove trust for a temporary preview CA, follow the instructions in the certificate walkthrough.

For an error or a busy port, see [Troubleshooting](../TROUBLESHOOTING.md). For development tests, see [TESTING.md](../TESTING.md).

For the live VirtualBox deployment, follow the [multi-VM installation](../INSTALLATION.md#1-first-time-virtualbox-configuration). Starting this Windows preview does not start the gateway or authorize student traffic.
