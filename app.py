from flask import Flask, render_template, request, session, flash, redirect, url_for
from datetime import datetime, date
import random
import hashlib
import json

app = Flask(__name__)
app.secret_key = "supersecretkey"

# ---------------- In-memory storage ----------------
users = {}  # Registered users
candidates_list = ["Candidate A", "Candidate B", "Candidate C"]

# ---------------- Blockchain Classes ----------------
class Block:
    def __init__(self, voter_email_hash, candidate, timestamp, previous_hash):
        self.voter_email_hash = voter_email_hash
        self.candidate = candidate
        self.timestamp = timestamp
        self.previous_hash = previous_hash
        self.hash = self.compute_hash()

    def compute_hash(self):
        block_string = json.dumps({
            "voter_email_hash": self.voter_email_hash,
            "candidate": self.candidate,
            "timestamp": self.timestamp,
            "previous_hash": self.previous_hash
        }, sort_keys=True).encode()
        return hashlib.sha256(block_string).hexdigest()

class Blockchain:
    def __init__(self):
        self.chain = []
        self.create_genesis_block()


    def create_genesis_block(self):
        genesis_block = Block("0", "Genesis", str(datetime.now()), "0")
        self.chain.append(genesis_block)

    def add_vote(self, voter_email, candidate):
        voter_hash = hashlib.sha256(voter_email.encode()).hexdigest()
        previous_hash = self.chain[-1].hash
        new_block = Block(voter_hash, candidate, str(datetime.now()), previous_hash)
        self.chain.append(new_block)

    def get_chain(self):
        return self.chain

# ---------------- Initialize blockchain ----------------
vote_chain = Blockchain()
voted_emails = set()  # Track who has voted

# ---------------- Routes ----------------
@app.route("/")
def home():
    return redirect(url_for("login"))

# ---------------- Voter Registration ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "").strip()
        dob_str = request.form.get("dob", "").strip()  # YYYY-MM-DD

        try:
            dob = datetime.strptime(dob_str, "%Y-%m-%d").date()
            today = date.today()
            age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        except ValueError:
            flash("Invalid Date of Birth format.", "danger")
            return render_template("register.html")

        if email in users:
            flash("Email already registered.", "danger")
        elif age < 18:
            flash("You must be at least 18 to register as a voter.", "danger")
        else:
            # Automatically verify users for testing
            users[email] = {
                "name": name,
                "password": password,
                "dob": dob_str,
                "age": age,
                "otp": None,
                "verified": True,  # ✅ Automatically verified
                "voter_id_file": None  # Optional: No file needed
            }
            flash(f"Registration successful! Age: {age}. You can now login.", "success")
            return redirect(url_for("login"))

    return render_template("register.html")

# ---------------- Login ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "").strip()

        if email in users and users[email]["password"] == password:
            otp = str(random.randint(100000, 999999))
            users[email]["otp"] = otp
            print(f"OTP for {email}: {otp}")  # For testing
            flash("OTP sent! Check console.", "info")
            return render_template("login.html", otp_required=True, email=email)
        else:
            flash("Invalid email or password.", "danger")

    return render_template("login.html", otp_required=False)

# ---------------- OTP Verification ----------------
@app.route("/verify-otp", methods=["POST"])
def verify_otp():
    email = request.form.get("email", "").strip().lower()
    otp_input = request.form.get("otp", "").strip()

    if email in users and users[email]["otp"] == otp_input:
        session["user"] = email
        users[email]["otp"] = None
        flash("Login successful!", "success")
        return render_template("dashboard.html", email=email, dob=users[email]["dob"],
                               age=users[email]["age"], verified=users[email]["verified"])
    else:
        flash("Invalid OTP.", "danger")
        return render_template("login.html", otp_required=True, email=email)

# ---------------- Dashboard ----------------
@app.route("/dashboard")
def dashboard():
    if "user" in session:
        email = session["user"]
        user = users[email]
        return render_template("dashboard.html", email=email, dob=user["dob"],
                               age=user["age"], verified=user["verified"])
    else:
        flash("Please login first.", "warning")
        return redirect(url_for("login"))

# ---------------- Voting ----------------
@app.route("/vote", methods=["GET", "POST"])
def vote():
    if "user" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("login"))

    email = session["user"]
    user = users[email]

    if not user["verified"]:
        flash("Your account is pending verification. You cannot vote yet.", "warning")
        return redirect(url_for("dashboard"))

    if email in voted_emails:
        flash("You have already voted.", "info")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        selected_candidate = request.form.get("candidate")
        vote_chain.add_vote(email, selected_candidate)
        voted_emails.add(email)
        flash(f"Your vote for {selected_candidate} has been recorded securely!", "success")
        return redirect(url_for("dashboard"))

    return render_template("vote.html", candidates=candidates_list)

# ---------------- Results with tally ----------------
@app.route("/results")
def results():
    if "user" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("login"))

    chain_data = []
    for idx, block in enumerate(vote_chain.get_chain()):
        if idx == 0:
            continue
        chain_data.append({
            "voter_hash": block.voter_email_hash,
            "candidate": block.candidate,
            "timestamp": block.timestamp,
            "block_hash": block.hash
        })

    tally = {c: 0 for c in candidates_list}
    for b in chain_data:
        tally[b["candidate"]] = tally.get(b["candidate"], 0) + 1

    return render_template("results.html", chain=chain_data, tally=tally)

# ---------------- Verify Vote ----------------
@app.route("/verify_vote", methods=["GET", "POST"])
def verify_vote():
    if "user" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("login"))

    vote_found = None
    integrity_status = None

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        voter_hash = hashlib.sha256(email.encode()).hexdigest()

        for block in vote_chain.get_chain()[1:]:
            if block.voter_email_hash == voter_hash:
                vote_found = block
                break

        chain = vote_chain.get_chain()
        integrity_ok = True
        for i in range(1, len(chain)):
            if chain[i].previous_hash != chain[i-1].hash or chain[i].hash != chain[i].compute_hash():
                integrity_ok = False
                break
        integrity_status = "✅ Blockchain is valid" if integrity_ok else "❌ Blockchain tampered!"

    return render_template("verify.html", block=vote_found, integrity_status=integrity_status)

# ---------------- Logout ----------------
@app.route("/logout")
def logout():
    session.pop("user", None)
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))

# ---------------- Run App ----------------
if __name__ == "__main__":
    app.run(debug=True)
