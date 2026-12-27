import datetime
import json
import os
import re
import hashlib
import feedparser
from bs4 import BeautifulSoup

JOBS_FILE = "jobs.json"
EXPIRE_KEEP_DAYS = 60  # लास्ट डेट निकलने के 60 दिन बाद ही हटेगी

CURRENT_YEAR = datetime.date.today().year


def load_existing_jobs():
    if not os.path.exists(JOBS_FILE):
        return []
    try:
        with open(JOBS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def parse_date_obj(date_str):
    if not date_str or date_str in ("Not Specified", "Check Notice"):
        return None
    clean = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", str(date_str).strip(), flags=re.IGNORECASE)
    formats = [
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%d %b, %Y",
        "%d %B, %Y",
    ]
    for fmt in formats:
        try:
            return datetime.datetime.strptime(clean, fmt).date()
        except ValueError:
            continue
    return None


def extract_last_date(text):
    patterns = [
        r"(?:last\s*date|apply\s*(?:before|till|by)|closing\s*date)[:\s\-]*(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})",
        r"(?:last\s*date|apply\s*(?:before|till|by)|closing\s*date)[:\s\-]*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})",
        r"(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})",
        r"(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            d = parse_date_obj(m.group(1))
            if d:
                return d.strftime("%Y-%m-%d")
    return ""


def parse_details(title, summary_html, category):
    soup = BeautifulSoup(summary_html or "", "html.parser")
    text = f"{title} {soup.get_text(' ', strip=True)}"
    t_low = title.lower()

    last_date = extract_last_date(text)

    post_match = re.search(r"(\d{1,6})\s*(?:posts|vacancies|vacancy|पद|भर्ती)", text, re.IGNORECASE)
    total_posts = f"{post_match.group(1)} Post" if post_match else "विज्ञप्ति देखें"

    if category in ("private", "fresher"):
        fee = "₹0/- (कोई शुल्क नहीं)"
        age_limit = "न्यूनतम 18 वर्ष (कंपनी नियम अनुसार)"
        eligibility = "12वीं / स्नातक / डिप्लोमा"
    elif category in ("result", "admit", "answerkey"):
        fee = "लागू नहीं"
        age_limit = "लागू नहीं"
        eligibility = "परीक्षा में शामिल उम्मीदवार"
    else:
        if any(k in t_low for k in ("bank", "ibps", "sbi", "rbi")):
            fee = "ऑफिशियल नोटिफिकेशन देखें"
        elif "upsssc" in t_low:
            fee = "लगभग ₹25/- (नोटिफिकेशन देखें)"
        else:
            fee = "नोटिफिकेशन के अनुसार"
        age_limit = "18–30 वर्ष (नियम अनुसार छूट)"

        if any(k in t_low for k in ("10th", "mts", "gd", "constable")):
            eligibility = "10वीं पास (High School)"
        elif any(k in t_low for k in ("12th", "chsl", "inter")):
            eligibility = "12वीं पास (Intermediate)"
        else:
            eligibility = "स्नातक / 12वीं / डिप्लोमा (नोटिफिकेशन देखें)"

    return last_date, fee, age_limit, total_posts, eligibility


def make_id(title, link):
    raw = f"{title.lower().strip()}|{link.strip()}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


def clean_title(raw_title):
    if " - " in raw_title:
        return raw_title.rsplit(" - ", 1)[0].strip()
    return raw_title.strip()


def update_statuses_and_prune(jobs_list):
    today = datetime.date.today()
    kept = []
    for job in jobs_list:
        ld_str = job.get("last_date", "")
        ld_obj = parse_date_obj(ld_str)
        pub_obj = parse_date_obj(job.get("published_date", "")) or today

        if ld_obj:
            days_past = (today - ld_obj).days
            if days_past > EXPIRE_KEEP_DAYS:
                continue  # 60 दिन पूरे होने पर ही हटाएँ
            job["status"] = "Expired" if days_past > 0 else "Active"
        else:
            # अगर डेट न मिले तो पब्लिश के 60 दिन तक Active/Check रखें, फिर हटाएँ
            age_days = (today - pub_obj).days
            if age_days > (EXPIRE_KEEP_DAYS + 25):
                continue
            job["status"] = "Active"

        kept.append(job)
    return kept


def fetch_jobs():
    today_str = datetime.date.today().strftime("%Y-%m-%d")
    yr = CURRENT_YEAR

    feeds_config = [
        # Sarkari Jobs
        {"category": "sarkari", "dept": "सरकारी भर्ती बोर्ड", "url": f"https://news.google.com/rss/search?q=Sarkari+Result+Online+Form+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},
        {"category": "sarkari", "dept": "SSC / Railway / Bank भर्ती", "url": f"https://news.google.com/rss/search?q=SSC+OR+Railway+OR+IBPS+Recruitment+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},
        {"category": "sarkari", "dept": "राज्य सरकार भर्ती (UP / Bihar / Raj)", "url": f"https://news.google.com/rss/search?q=UPSSSC+OR+BPSC+OR+Police+Vacancy+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},
        {"category": "sarkari", "dept": "10वीं / 12वीं पास सरकारी नौकरी", "url": f"https://news.google.com/rss/search?q=10th+Pass+OR+12th+Pass+Govt+Jobs+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},

        # Private & WFH
        {"category": "private", "dept": "प्राइवेट एवं कॉर्पोरेट सेक्टर", "url": f"https://news.google.com/rss/search?q=Private+Company+Hiring+India+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},
        {"category": "private", "dept": "Work From Home & Bank Jobs", "url": f"https://news.google.com/rss/search?q=Work+From+Home+OR+HDFC+OR+ICICI+Hiring+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},

        # Freshers
        {"category": "fresher", "dept": "फ्रेशर हायरिंग ड्राइव", "url": f"https://news.google.com/rss/search?q=Freshers+Off+Campus+Drive+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},
        {"category": "fresher", "dept": "IT & Graduate Walk-In", "url": f"https://news.google.com/rss/search?q=TCS+OR+Infosys+OR+Wipro+Freshers+Hiring+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},

        # Result / Admit Card / Answer Key
        {"category": "result", "dept": "परीक्षा परिणाम बोर्ड", "url": f"https://news.google.com/rss/search?q=Sarkari+Result+Declared+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},
        {"category": "admit", "dept": "प्रवेश पत्र पोर्टल", "url": f"https://news.google.com/rss/search?q=Exam+Admit+Card+Download+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},
        {"category": "answerkey", "dept": "आंसर की पोर्टल", "url": f"https://news.google.com/rss/search?q=Official+Answer+Key+Download+{yr}+when:14d&hl=en-IN&gl=IN&ceid=IN:en"},
    ]

    existing_jobs = load_existing_jobs()
    existing_titles = {j.get("title", "").lower().strip() for j in existing_jobs}
    added = 0

    for feed in feeds_config:
        try:
            parsed = feedparser.parse(feed["url"])
            for entry in parsed.entries[:25]:
                raw_title = entry.get("title", "").strip()
                link = entry.get("link", "").strip()
                summary = entry.get("summary", "")
                if not raw_title or not link:
                    continue

                title = clean_title(raw_title)
                if title.lower() in existing_titles:
                    continue

                last_date, fee, age_limit, total_posts, eligibility = parse_details(
                    title, summary, feed["category"]
                )

                job = {
                    "id": make_id(title, link),
                    "title": title,
                    "company_dept": feed["dept"],
                    "apply_link": link,
                    "published_date": today_str,
                    "last_date": last_date,
                    "status": "Active",
                    "category": feed["category"],
                    "fee": fee,
                    "age_limit": age_limit,
                    "eligibility": eligibility,
                    "total_posts": total_posts,
                }
                existing_jobs.insert(0, job)
                existing_titles.add(title.lower())
                added += 1
        except Exception as e:
            print(f"Feed error ({feed['dept']}): {e}")

    final_jobs = update_statuses_and_prune(existing_jobs)

    # Active जॉब्स ऊपर, Expired नीचे
    final_jobs.sort(
        key=lambda j: (
            0 if j.get("status") == "Active" else 1,
            j.get("published_date", ""),
        ),
        reverse=False,
    )
    active = [j for j in final_jobs if j.get("status") == "Active"]
    expired = [j for j in final_jobs if j.get("status") != "Active"]
    active.sort(key=lambda j: j.get("published_date", ""), reverse=True)
    expired.sort(key=lambda j: j.get("last_date", ""), reverse=True)
    ordered = active + expired

    with open(JOBS_FILE, "w", encoding="utf-8") as f:
        json.dump(ordered, f, ensure_ascii=False, indent=2)

    print(f"Added: {added} | Active: {len(active)} | Expired (kept up to 60d): {len(expired)}")


if __name__ == "__main__":
    fetch_jobs()
