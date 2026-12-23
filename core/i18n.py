"""English / Tamil switch.

Pages are written in English. When the visitor picked Tamil (cookie "lang"),
LanguageMiddleware rewrites the finished HTML: every text and the visible
attributes (placeholder, title, aria-label, alt, confirm messages) whose
English text is listed below are swapped for Tamil. Data the user typed
(customer and product names, notes) is left as it is. Wording follows the
original app's Tamil translation wherever it has one.
"""
import html as _html
import re

LANGS = ("en", "ta")
COOKIE = "lang"

TA = {
    # menu / top bar
    "Products": "பொருட்கள்",
    "Stock": "இருப்பு",
    "Sales": "விற்பனை",
    "Branch Transfer": "கிளை பரிமாற்றம்",
    "Packing Labour": "பேக்கிங் தொழிலாளர்",
    "Personal Expenditure": "தனிப்பட்ட செலவுகள்",
    "Stock History": "இருப்பு வரலாறு",
    "Supplier Ledger": "வழங்குபவர் கணக்கு",
    "Purchase Entries": "கொள்முதல் பதிவுகள்",
    "Transportation": "போக்குவரத்து",
    "Reports": "அறிக்கைகள்",
    "Settings": "அமைப்புகள்",
    "Logout": "வெளியேறு",
    "Menu": "மெனு",
    "Search": "தேடு",
    "Back": "பின்செல்",
    "Share": "பகிர்",
    "Add": "சேர்",
    "Delete": "நீக்கு",
    "⚠ No Internet — showing last saved data": "⚠ இணையம் இல்லை — கடைசியாக சேமித்த தரவு",
    # dashboard
    "● LIVE": "● நேரலை",
    "● OFFLINE": "● ஆஃப்லைன்",
    "• LIVE": "• நேரலை",
    "Current Balance": "தற்போதைய இருப்பு",
    "Expenses": "செலவுகள்",
    "Total Stock": "மொத்த இருப்பு",
    "Balance Stock": "மீதமுள்ள இருப்பு",
    "Stock Sales History": "இருப்பு விற்பனை வரலாறு",
    "Purchases": "கொள்முதல்",
    "Monthly Purchases": "மாதாந்திர கொள்முதல்",
    "Today Balance": "இன்றைய இருப்பு",
    "Monthly Balance": "மாதாந்திர இருப்பு",
    # search
    "Search bills, products...": "பில்கள், பொருட்களைத் தேடு...",
    "No Results": "முடிவுகள் இல்லை",
    "SALE": "விற்பனை",
    "PRODUCT": "பொருள்",
    "SUPPLIER": "வழங்குபவர்",
    "PURCHASE": "கொள்முதல்",
    "PERSONAL": "தனிப்பட்ட",
    "EXPENSE": "செலவு",
    "Personal Spent": "தனிப்பட்ட செலவு",
    # products
    "Add Product": "பொருள் சேர்க்கவும்",
    "Edit Product": "பொருளைத் திருத்து",
    "Product Name": "பொருளின் பெயர்",
    "Product": "பொருள்",
    "Unit": "அலகு",
    "Opening Stock": "தொடக்க இருப்பு",
    "Current Stock": "தற்போதைய இருப்பு",
    "Rate / Bag (₹)": "மூட்டை விலை (₹)",
    "Rate / Kg (₹)": "கிலோ விலை (₹)",
    "Purchase Rate (₹)": "கொள்முதல் விலை (₹)",
    "Save Product": "பொருளைச் சேமி",
    "Update Product": "பொருளைப் புதுப்பி",
    "Stock changes come from Add Stock and sales, so it is not edited here.":
        "இருப்பு, \"இருப்பு சேர்\" மற்றும் விற்பனை மூலம் மட்டுமே மாறும்; இங்கே திருத்த முடியாது.",
    "No products.": "பொருட்கள் இல்லை.",
    "No products. Add products first.": "பொருட்கள் இல்லை. முதலில் பொருட்களைச் சேர்க்கவும்.",
    "Product added.": "பொருள் சேர்க்கப்பட்டது.",
    # units
    "Bags": "மூட்டைகள்",
    "Kg": "கிலோ",
    "Ton": "டன்",
    # sales
    "Customer Details": "வாடிக்கையாளர் விவரங்கள்",
    "Enter customer information": "வாடிக்கையாளர் தகவலை உள்ளிடவும்",
    "Customer Name": "வாடிக்கையாளர் பெயர்",
    "Mobile Number": "மொபைல் எண்",
    "Date :": "தேதி :",
    "Time :": "நேரம் :",
    "Invoice :": "பில் எண் :",
    "Customer :": "வாடிக்கையாளர் :",
    "Payment :": "பணம் :",
    "TOTAL": "மொத்தம்",
    "CASH": "ரொக்கம்",
    "Select products to add into cart": "பில்லில் சேர்க்க பொருட்களைத் தேர்ந்தெடுக்கவும்",
    "Cash": "ரொக்கம்",
    "Online": "ஆன்லைன்",
    "Mixed": "கலப்பு",
    "Total:": "மொத்தம்:",
    "Total": "மொத்தம்",
    "Save Sale": "விற்பனையைச் சேமி",
    "New Sale": "புதிய விற்பனை",
    "Today's Online Breakdown": "இன்றைய ஆன்லைன் விவரம்",
    "Today's Summary": "இன்றைய விற்பனை சுருக்கம்",
    "Today Total": "இன்று மொத்தம்",
    "Other": "இதர",
    "No sales yet.": "இன்னும் விற்பனை இல்லை.",
    "Add at least one item.": "குறைந்தது ஒரு பொருளைச் சேர்க்கவும்.",
    "Add at least one product.": "குறைந்தது ஒரு பொருளைச் சேர்க்கவும்.",
    # stock
    "Total Bags Added": "மொத்த சேர்க்கப்பட்ட மூட்டைகள்",
    "No Stock Available": "இருப்பு இல்லை",
    "Add Stock": "இருப்பு சேர்க்கவும்",
    "Days": "நாட்கள்",
    "Select product…": "பொருளைத் தேர்ந்தெடுக்கவும்…",
    "No entries.": "பதிவுகள் இல்லை.",
    # supplier ledger
    "Total Amount": "மொத்த தொகை",
    "Bal": "மீதி",
    "Closed": "முடிந்தது",
    "Date": "தேதி",
    "Monthly": "மாதாந்திரம்",
    "Amount": "தொகை",
    "Add Ledger Entry": "கணக்கு பதிவு சேர்க்கவும்",
    "Bill Date": "பில் தேதி",
    "Amount (₹)": "தொகை (₹)",
    "Advance Paid (₹)": "முன்பணம் (₹)",
    "Payment": "பணம் செலுத்துதல்",
    "Payment Type": "பணம் செலுத்தும் முறை",
    "Pending Amount (₹)": "நிலுவைத் தொகை (₹)",
    "Cash Amount (₹)": "ரொக்கத் தொகை (₹)",
    "Online Amount (₹)": "ஆன்லைன் தொகை (₹)",
    "Closing Date": "முடிவு தேதி",
    "Closing Amount (₹)": "முடிவு தொகை (₹)",
    "Save Entry": "பதிவைச் சேமி",
    "No ledger entries.": "கணக்கு பதிவுகள் இல்லை.",
    "Ledger entry added.": "கணக்கு பதிவு சேர்க்கப்பட்டது.",
    # purchases
    "Total Purchases": "மொத்த கொள்முதல்",
    "Entries": "பதிவுகள்",
    "Add Purchase": "கொள்முதல் பதிவு சேர்க்க",
    "Company": "நிறுவனம்",
    "Company Weight": "நிறுவன எடை",
    "Received Weight": "பெறப்பட்ட எடை",
    "Driver / Vehicle": "ஓட்டுநர் / வாகனம்",
    "Driver Name": "ஓட்டுநர் பெயர்",
    "Driver Number": "ஓட்டுநர் எண்",
    "Vehicle Number": "வாகன எண்",
    "Vehicle Payment (₹)": "வாகனக் கூலி (₹)",
    "Brokerage (₹)": "தரகர் கட்டணம் (₹)",
    "Driver Tips (₹)": "ஓட்டுநர் டிப்ஸ் (₹)",
    "Costs": "செலவுகள்",
    "Packing Cost (₹)": "பேக்கிங் செலவு (₹)",
    "Empty Bags": "சணல் பை எண்ணிக்கை",
    "Empty Bags Rate (₹)": "சணல் பை விலை (₹)",
    "Petrol (₹)": "பெட்ரோல் (₹)",
    "Food (₹)": "உணவு (₹)",
    "Others (₹)": "பிற செலவுகள் (₹)",
    "Others Description": "பிற செலவுகள் விவரம்",
    "Total Cost (₹)": "மொத்த செலவு (₹)",
    "Save Purchase": "கொள்முதலைச் சேமி",
    "No purchase entries.": "கொள்முதல் பதிவுகள் இல்லை.",
    "Purchase added.": "கொள்முதல் சேர்க்கப்பட்டது.",
    # personal / expenses
    "Food": "உணவு",
    "Diesel": "டீசல்",
    "Petrol": "பெட்ரோல்",
    "Add Personal Expense": "தனிப்பட்ட செலவை சேர்க்கவும்",
    "Title": "தலைப்பு",
    "Note": "குறிப்பு",
    "Save": "சேமி",
    "No personal expenses.": "தனிப்பட்ட செலவுகள் எதுவும் சேர்க்கப்படவில்லை",
    "Personal expense added.": "தனிப்பட்ட செலவு சேர்க்கப்பட்டது.",
    "Expenses & Salary": "செலவுகள் & சம்பளம்",
    "Total Expenses": "மொத்த செலவுகள்",
    "No expenses added.": "செலவுகள் எதுவும் சேர்க்கப்படவில்லை.",
    "Add Expense / Salary": "செலவு / சம்பளம் சேர்க்கவும்",
    "Type": "வகை",
    "Expense": "செலவு",
    "Salary": "சம்பளம்",
    "Staff Name": "ஊழியர் பெயர்",
    "Expense added.": "செலவு சேர்க்கப்பட்டது.",
    # transportation / packing / branch
    "Trips": "பயணங்கள்",
    "No transportation records.": "போக்குவரத்து பதிவுகள் இல்லை",
    "Add Transportation": "போக்குவரத்து சேர்க்கவும்",
    "Route From": "எங்கிருந்து",
    "Route To": "சேருமிடம்",
    "Total KM": "மொத்த KM",
    "Total Amount (₹)": "மொத்த தொகை (₹)",
    "Total Cost": "மொத்த செலவு",
    "Transportation added.": "போக்குவரத்து சேர்க்கப்பட்டது.",
    "Records": "பதிவுகள்",
    "No labour records.": "தொழிலாளர் பதிவுகள் இல்லை",
    "Add Packing / Labour": "பேக்கிங் தொழிலாளர் சேர்க்கவும்",
    "Packing / labour added.": "பேக்கிங் / தொழிலாளர் சேர்க்கப்பட்டது.",
    "No branch transfers.": "கிளை பரிமாற்றங்கள் இல்லை.",
    "Add Branch Transfer": "கிளை பரிமாற்றம் சேர்க்கவும்",
    "Branch transfer added.": "கிளை பரிமாற்றம் சேர்க்கப்பட்டது.",
    "From": "எங்கிருந்து",
    "To": "சேருமிடம்",
    # today / monthly / reports
    "Today": "இன்று",
    "Exp": "செலவு",
    "Previous Days": "முந்தைய நாட்கள்",
    "This Month": "இந்த மாதம்",
    "Previous Months": "முந்தைய மாதங்கள்",
    "No previous records.": "முந்தைய பதிவுகள் இல்லை.",
    "Daily Sales": "தினசரி விற்பனை",
    "Monthly Sales": "மாதாந்திர விற்பனை",
    "No sales data.": "விற்பனை தரவு இல்லை",
    # settings
    "Manage backup, reset & server data": "காப்பு, மீட்டமைப்பு & சர்வர் தரவு",
    "Change Password": "கடவுச்சொல்லை மாற்று",
    "Update your account password": "உங்கள் கணக்கின் கடவுச்சொல்லைப் புதுப்பிக்கவும்",
    "Update Password": "கடவுச்சொல்லைப் புதுப்பி",
    "New password": "புதிய கடவுச்சொல்",
    "Confirm password": "கடவுச்சொல்லை உறுதிப்படுத்தவும்",
    "Login PIN": "உள்நுழைவு PIN",
    "PIN is set — tap to change or remove": "PIN அமைக்கப்பட்டுள்ளது — மாற்ற அல்லது நீக்க தட்டவும்",
    "Log in with a 4-digit PIN instead of the password":
        "கடவுச்சொல்லுக்கு பதிலாக 4 இலக்க PIN மூலம் உள்நுழையவும்",
    "New 4-digit PIN": "புதிய 4 இலக்க PIN",
    "Confirm PIN": "PIN-ஐ உறுதிப்படுத்தவும்",
    "Change PIN": "PIN மாற்று",
    "Save PIN": "PIN சேமி",
    "Remove PIN": "PIN நீக்கு",
    "Remove the login PIN?": "உள்நுழைவு PIN-ஐ நீக்கவா?",
    "Reset All Data": "அனைத்து தரவையும் மீட்டமை",
    "Delete all server data": "சர்வரின் அனைத்து தரவையும் நீக்கு",
    "Reset Sales": "விற்பனையை மீட்டமை",
    "Clear sales history": "விற்பனை வரலாற்றை அழி",
    "Reset Expenses": "செலவுகளை மீட்டமை",
    "Remove expense records": "செலவு பதிவுகளை நீக்கு",
    "Reset Branch Stock": "கிளை இருப்பை மீட்டமை",
    "Clear branch transfer data": "கிளை பரிமாற்ற தரவை அழி",
    "Reset Packing Labour": "பேக்கிங் தொழிலாளரை மீட்டமை",
    "Clear packing labour records": "பேக்கிங் தொழிலாளர் பதிவுகளை அழி",
    "Reset Products": "பொருட்களை மீட்டமை",
    "Clear product list": "பொருள் பட்டியலை அழி",
    "Reset Stock": "இருப்பை மீட்டமை",
    "Clear stock history": "இருப்பு வரலாற்றை அழி",
    "Reset Supplier Ledger": "வழங்குபவர் கணக்கை மீட்டமை",
    "Clear supplier ledger": "வழங்குபவர் கணக்கை அழி",
    "Reset Purchases": "கொள்முதல்களை மீட்டமை",
    "Clear purchase entries": "கொள்முதல் பதிவுகளை அழி",
    "Reset Transportation": "போக்குவரத்தை மீட்டமை",
    "Clear transportation records": "போக்குவரத்து பதிவுகளை அழி",
    "Reset Personal": "தனிப்பட்ட செலவுகளை மீட்டமை",
    "Clear personal expenditure": "தனிப்பட்ட செலவுகளை அழி",
    "PIN must be exactly 4 digits.": "PIN சரியாக 4 இலக்கங்களாக இருக்க வேண்டும்.",
    "PINs do not match.": "PIN-கள் பொருந்தவில்லை.",
    "That PIN is taken by another user. Choose a different PIN.":
        "அந்த PIN வேறொருவரால் பயன்படுத்தப்படுகிறது. வேறு PIN-ஐத் தேர்ந்தெடுக்கவும்.",
    "Login PIN saved. Type it on the login screen to log in.":
        "உள்நுழைவு PIN சேமிக்கப்பட்டது. உள்நுழைய அதை உள்ளிடவும்.",
    "Login PIN removed.": "உள்நுழைவு PIN நீக்கப்பட்டது.",
    "Password must be at least 4 characters.": "கடவுச்சொல் குறைந்தது 4 எழுத்துகள் இருக்க வேண்டும்.",
    "Passwords do not match.": "கடவுச்சொற்கள் பொருந்தவில்லை.",
    "Password updated.": "கடவுச்சொல் புதுப்பிக்கப்பட்டது.",
    "All server data deleted.": "சர்வரின் அனைத்து தரவும் நீக்கப்பட்டது.",
    "Sales history cleared.": "விற்பனை வரலாறு அழிக்கப்பட்டது.",
    "Expense records removed.": "செலவு பதிவுகள் நீக்கப்பட்டன.",
    "Branch transfer data cleared.": "கிளை பரிமாற்ற தரவு அழிக்கப்பட்டது.",
    "Packing labour records cleared.": "பேக்கிங் தொழிலாளர் பதிவுகள் அழிக்கப்பட்டன.",
    "Products cleared.": "பொருட்கள் அழிக்கப்பட்டன.",
    "Stock history cleared.": "இருப்பு வரலாறு அழிக்கப்பட்டது.",
    "Supplier ledger cleared.": "வழங்குபவர் கணக்கு அழிக்கப்பட்டது.",
    "Purchase entries cleared.": "கொள்முதல் பதிவுகள் அழிக்கப்பட்டன.",
    "Transportation records cleared.": "போக்குவரத்து பதிவுகள் அழிக்கப்பட்டன.",
    "Personal expenditure cleared.": "தனிப்பட்ட செலவுகள் அழிக்கப்பட்டன.",
    # login
    "JK Traders — Login": "JK Traders — உள்நுழைவு",
    "Manage your business smartly": "உங்கள் வணிகத்தை எளிதாக நிர்வகிக்கவும்",
    "Password": "கடவுச்சொல்",
    "Email": "மின்னஞ்சல்",
    "Enter your 4-digit PIN": "உங்கள் 4 இலக்க PIN-ஐ உள்ளிடவும்",
    "Remember Me": "என்னை நினைவில் கொள்",
    "Login": "உள்நுழை",
    "Invalid email or password": "மின்னஞ்சல் அல்லது கடவுச்சொல் தவறு",
    "No PIN is set yet. Log in with your password.":
        "இன்னும் PIN அமைக்கப்படவில்லை. கடவுச்சொல் மூலம் உள்நுழையவும்.",
    # maintenance
    "JK Traders — Under Maintenance": "JK Traders — பராமரிப்பில் உள்ளது",
    "Under Maintenance": "பராமரிப்பில் உள்ளது",
    "The application is under maintenance right now.": "செயலி தற்போது பராமரிப்பில் உள்ளது.",
    "Please try again after some time.": "சிறிது நேரம் கழித்து மீண்டும் முயற்சிக்கவும்.",
    "Try Again": "மீண்டும் முயற்சி",
}

_MONTHS = {"Jan": "ஜன.", "Feb": "பிப்.", "Mar": "மார்.", "Apr": "ஏப்.", "May": "மே",
           "Jun": "ஜூன்", "Jul": "ஜூலை", "Aug": "ஆக.", "Sep": "செப்.", "Oct": "அக்.",
           "Nov": "நவ.", "Dec": "டிச."}
_UNIT = {"Bags": "மூட்டைகள்", "bags": "மூட்டைகள்", "bag": "மூட்டை",
         "Kg": "கிலோ", "kg": "கிலோ", "Ton": "டன்"}
N = r"(-?[\d,]+(?:\.\d+)?)"


class Html(str):
    """A translation that carries a little markup (a smaller unit word)."""


def _num_unit(num, unit):
    return Html(f'{num} <small class="unit">{_UNIT[unit]}</small>')
AMT = r"(-?₹ ?[\d,]+(?:\.\d+)?)"

# Text with numbers in it: (pattern, replacement); \1.. are kept as they are.
PATTERNS = [(re.compile("^" + p + "$"), r) for p, r in [
    (N + r" (Bags|Kg|Ton)", lambda m: _num_unit(m[1], m[2])),
    (r"Stock: " + N + r" (Bags|Kg|Ton) · Tap to edit",
     lambda m: f"இருப்பு: {m[1]} {_UNIT[m[2]]} · திருத்த தட்டவும்"),
    (r"Rate " + AMT + r" / (bag|kg|Kg)", lambda m: f"விலை {m[1]} / {_UNIT[m[2]]}"),
    (r"IN: " + N, lambda m: f"உள்: {m[1]}"),
    (r"OUT: " + N, lambda m: f"வெளியே: {m[1]}"),
    (r"S: " + AMT, lambda m: f"வி: {m[1]}"),
    (r"E: " + AMT, lambda m: f"செ: {m[1]}"),
    (r"Other " + AMT, lambda m: f"இதர {m[1]}"),
    (r"Cash " + AMT, lambda m: f"ரொக்கம் {m[1]}"),
    (AMT + r" Total", lambda m: f"மொத்தம் {m[1]}"),
    (N + r" Bags \| " + AMT + r" Total",
     lambda m: f"{m[1]} மூட்டைகள்\xa0\xa0|\xa0\xa0மொத்தம் {m[2]}"),
    (r"(\d\d/\d\d/\d{4}) · " + N + r" bags · " + N + r" kg",
     lambda m: f"{m[1]} · {m[2]} மூட்டைகள் · {m[3]} கிலோ"),
    (r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{4})",
     lambda m: f"{_MONTHS[m[1]]} {m[2]}"),
    (r"(.+) \(stock " + N + r"\)", lambda m: f"{m[1]} (இருப்பு {m[2]})"),
    (r"Quantity to Add \((Bags|Kg|Ton)\)", lambda m: f"சேர்க்க வேண்டிய அளவு ({_UNIT[m[1]]})"),
    (r"Stock — Total Bags Added: " + N,
     lambda m: f"இருப்பு — மொத்த சேர்க்கப்பட்ட மூட்டைகள்: {m[1]}"),
    (r"Bill saved — " + AMT + r"\.", lambda m: f"பில் சேமிக்கப்பட்டது — {m[1]}."),
    (r"(.+) updated\.", lambda m: f"{m[1]} புதுப்பிக்கப்பட்டது."),
    (r"Added " + N + r" to (.+)\.", lambda m: f"{m[2]}-க்கு {m[1]} சேர்க்கப்பட்டது."),
    (r"Too many wrong PINs\. Use your password, or try again in (\d+) min\.",
     lambda m: f"பல முறை தவறான PIN. கடவுச்சொல்லைப் பயன்படுத்தவும், அல்லது {m[1]} நிமிடம் கழித்து முயற்சிக்கவும்."),
    (r"Wrong PIN\. (\d+) tr(?:y|ies) left\.",
     lambda m: f"தவறான PIN. இன்னும் {m[1]} முயற்சிகள் உள்ளன."),
    (r"(.+): are you sure\? This cannot be undone\.",
     lambda m: f"{lookup(m[1]) or m[1]}: உறுதியாகவா? இதை மீட்க முடியாது."),
]]

# Strings inside <script> are code: only these are translated there.
JS_TEXT = {"Add at least one product."}
_JS_PATTERN = re.compile(r"^Stock — Total Bags Added: ")


def lookup(text):
    """Tamil for one English text, or None when it is not ours (e.g. data)."""
    t = TA.get(text)
    if t is not None:
        return t
    for rx, rep in PATTERNS:
        m = rx.match(text)
        if m:
            return rep(m)
    return None


def _tx(raw, quote=False):
    """Translate a raw HTML text/attribute value, keeping spacing and entities safe."""
    plain = _html.unescape(raw)
    core = " ".join(plain.split())
    if not core or not re.search(r"[A-Za-z]", core):
        return raw
    t = lookup(core)
    if t is None:
        return raw
    lead = plain[:len(plain) - len(plain.lstrip())]
    trail = plain[len(plain.rstrip()):]
    if isinstance(t, Html):
        if not quote:
            esc = lambda x: _html.escape(x, quote=False).replace("\xa0", "&nbsp;")
            return esc(lead) + t + esc(trail)
        t = re.sub(r"<[^>]+>", "", t)
    return _html.escape(lead + t + trail, quote=quote).replace("\xa0", "&nbsp;")


_TOKENS = re.compile(r"(?is)<(script|style|textarea)\b[^>]*>.*?</\1\s*>|<!--.*?-->|<[^>]+>|[^<]+")
_ATTR = re.compile(r'(\s(?:placeholder|title|aria-label|alt)=")([^"]*)(")')
_HANDLER = re.compile(r'(\son(?:submit|click)=")([^"]*)(")')
_QUOTED = re.compile(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"")


def _js_strings(code, attr=False):
    def rep(m):
        q = "'" if m.group(1) is not None else '"'
        s = m.group(1) if m.group(1) is not None else m.group(2)
        plain = _html.unescape(s) if attr else s
        if plain in JS_TEXT or _JS_PATTERN.match(plain) or (attr and lookup(plain)):
            t = lookup(plain)
            if t:
                t = t.replace("\\", "\\\\").replace(q, "\\" + q)
                return q + (_html.escape(t, quote=True) if attr else t) + q
        return m.group(0)
    return _QUOTED.sub(rep, code)


def translate_html(doc):
    def tok(m):
        s = m.group(0)
        if s.startswith("<"):
            low = s[:9].lower()
            if low.startswith("<script"):
                return _js_strings(s)
            if low.startswith(("<style", "<textarea", "<!--")):
                return s
            s = _ATTR.sub(lambda a: a.group(1) + _tx(a.group(2), quote=True) + a.group(3), s)
            return _HANDLER.sub(lambda a: a.group(1) + _js_strings(a.group(2), attr=True) + a.group(3), s)
        return _tx(s)
    doc = _TOKENS.sub(tok, doc)
    return doc.replace('<html lang="en">', '<html lang="ta">', 1)
