import os
import google_auth_oauthlib.flow
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from flask import Flask, render_template_string, request, redirect, url_for, session, flash
from werkzeug.utils import secure_filename

app = Flask(__name__)
# Security: Use environment variable or fallback for dev
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev_key_only_change_in_prod")

# CONFIGURATION
# Render requires using /tmp/ for temporary file storage
UPLOAD_FOLDER = '/tmp'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# OAUTH CONFIGURATION
# These keys come from Render Environment Variables
CLIENT_CONFIG = {
    "web": {
        "client_id": os.environ.get("GOOGLE_CLIENT_ID"),
        "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET"),
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
        # This must match what is in Render and Google Cloud Console
        "redirect_uris": [os.environ.get("REDIRECT_URI")]
    }
}
SCOPES = ['https://www.googleapis.com/auth/gmail.send']

# --- FRONTEND UI ---
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Automated Outreach</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
        .btn-primary { background-color: #000; color: #fff; transition: all 0.2s; }
        .btn-primary:hover { background-color: #333; transform: translateY(-1px); }
        .glass-input { border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px; width: 100%; outline: none; transition: border 0.2s; }
        .glass-input:focus { border-color: #000; }
    </style>
</head>
<body class="bg-white text-gray-900 h-screen flex flex-col items-center justify-center">

    <div class="w-full max-w-md p-8">
        <h1 class="text-3xl font-bold mb-2 tracking-tight">Outreach System</h1>
        <p class="text-gray-500 mb-8">Automate your email campaigns securely.</p>

        {% with messages = get_flashed_messages() %}
          {% if messages %}
            <div class="mb-4 p-4 bg-gray-100 border border-gray-300 rounded text-sm text-gray-800">
              {{ messages[0] }}
            </div>
          {% endif %}
        {% endwith %}

        <!-- STEP 1: LOGIN -->
        {% if not is_logged_in %}
        <div class="space-y-4">
            <p class="text-sm">Please sign in to enable email automation.</p>
            <a href="/login" class="btn-primary w-full py-3 rounded-lg font-medium flex justify-center items-center">
                Sign in with Google
            </a>
        </div>

        <!-- STEP 2: DASHBOARD -->
        {% else %}
        <form action="/process" method="POST" enctype="multipart/form-data" class="space-y-6">
            
            <!-- File Upload -->
            <div>
                <label class="block text-sm font-semibold mb-2">Upload Leads (PDF)</label>
                <input type="file" name="file" accept=".pdf" class="glass-input" required>
            </div>

            <!-- Donation Section -->
            <div class="p-6 border border-gray-200 rounded-xl bg-gray-50">
                <label class="block text-sm font-semibold mb-2">Support the Project (SOL)</label>
                <div class="flex gap-2 mb-4">
                    <input type="number" id="solAmount" step="0.01" placeholder="0.05" class="glass-input" oninput="updateLink()">
                    <span class="flex items-center px-4 bg-gray-200 rounded-md font-bold">SOL</span>
                </div>
                <div class="flex items-start gap-2 mb-4">
                    <input type="checkbox" id="terms" required class="mt-1">
                    <label for="terms" class="text-xs text-gray-500">
                        I agree to the <a href="#" class="underline">Privacy Policy</a>. Donations are non-refundable.
                    </label>
                </div>
                <a id="payBtn" href="#" target="_blank" class="block w-full text-center py-2 border border-black rounded-lg text-sm font-bold hover:bg-gray-100 transition">
                    Send Donation
                </a>
            </div>

            <button type="submit" class="btn-primary w-full py-3 rounded-lg font-bold text-lg shadow-lg">
                Start Automation
            </button>
        </form>
        
        <div class="mt-6 text-center">
            <a href="/logout" class="text-xs text-gray-400 hover:text-black">Logout</a>
        </div>
        {% endif %}

        <div class="mt-12 text-center text-xs text-gray-300">
            &copy; 2026 Outreach Systems. Secure & Encrypted.
        </div>
    </div>

    <script>
        const wallet = "4XLckyU64gq1KLwvG71TYEpHps7AKsWoTF3Uu6wD31Zd";
        function updateLink() {
            const amount = document.getElementById('solAmount').value || '0.05';
            const link = `solana:${wallet}?amount=${amount}&label=Donation`;
            document.getElementById('payBtn').href = link;
        }
        updateLink();
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE, is_logged_in=('credentials' in session))

@app.route('/login')
def login():
    try:
        flow = google_auth_oauthlib.flow.Flow.from_client_config(CLIENT_CONFIG, scopes=SCOPES)
        flow.redirect_uri = CLIENT_CONFIG['web']['redirect_uris'][0]
        authorization_url, state = flow.authorization_url(access_type='offline', include_granted_scopes='true')
        session['state'] = state
        return redirect(authorization_url)
    except Exception as e:
        return f"Login Error: {str(e)} <br><br>Make sure GOOGLE_CLIENT_ID and REDIRECT_URI are set in Render Environment."

@app.route('/callback')
def callback():
    try:
        state = session.get('state')
        flow = google_auth_oauthlib.flow.Flow.from_client_config(CLIENT_CONFIG, scopes=SCOPES, state=state)
        flow.redirect_uri = CLIENT_CONFIG['web']['redirect_uris'][0]
        flow.fetch_token(authorization_response=request.url)
        
        creds = flow.credentials
        session['credentials'] = {
            'token': creds.token,
            'refresh_token': creds.refresh_token,
            'token_uri': creds.token_uri,
            'client_id': creds.client_id,
            'client_secret': creds.client_secret,
            'scopes': creds.scopes
        }
        return redirect(url_for('index'))
    except Exception as e:
        return f"Callback Error: {str(e)} <br><br>Make sure the Redirect URI in Google Console matches your Render URL exactly."

@app.route('/process', methods=['POST'])
def process():
    if 'credentials' not in session:
        return redirect(url_for('login'))
        
    if 'file' not in request.files:
        flash('No file detected.')
        return redirect(url_for('index'))
        
    file = request.files['file']
    if file.filename == '':
        flash('No selected file')
        return redirect(url_for('index'))
        
    if file and file.filename.lower().endswith('.pdf'):
        try:
            filename = secure_filename(file.filename)
            # Save to /tmp/ to avoid Render Read-Only errors
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            # --- EMAIL LOGIC WOULD START HERE ---
            flash(f'Success! {filename} uploaded. (Email automation ready to hook up)')
            return redirect(url_for('index'))
        except Exception as e:
            flash(f'Error saving file: {str(e)}')
            return redirect(url_for('index'))
    
    flash('Invalid file. Please upload a PDF.')
    return redirect(url_for('index'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    # Local dev only
    os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'
    app.run(debug=True)
