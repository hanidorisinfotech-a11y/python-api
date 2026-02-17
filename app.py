from flask import Flask, jsonify
import pandas as pd
import requests
import re

app = Flask(__name__)

# ==================================================
# CONFIG
# ==================================================
BASE_API_URL = "https://us-central1-rfid-stock-pro.cloudfunctions.net/cloudFunctionsApi/api/sell"

TRENDING_DAYS = 45
LONG_TERM_DAYS = 365
UPCOMING_DAYS = 90

# ==================================================
# LOAD DATA (DYNAMIC COMPANY)
# ==================================================
def load_data(companyName):
    url = f"{BASE_API_URL}/{companyName}"
    res = requests.get(url, timeout=30)
    res.raise_for_status()
    return res.json()

# ==================================================
# WEIGHT EXTRACTION
# ==================================================
def extract_weight(product):
    desc = str(product.get("description", "")).lower()

    patterns = [
        r'weight\s*\(g\)\s*[-:]\s*(\d+\.?\d*)',
        r'weight\s*[-:]\s*(\d+\.?\d*)',
        r'(\d+\.?\d*)\s*(kg|g|gm)'
    ]

    for pat in patterns:
        match = re.search(pat, desc)
        if match:
            value = float(match.group(1))
            if len(match.groups()) > 1 and match.group(2) == "kg":
                return value * 1000
            return value
    return None

# ==================================================
# CORE ANALYSIS LOGIC
# ==================================================
def run_analysis(companyName):
    api_data = load_data(companyName)
    rows = []

    for order in api_data.get("data", []):
        sale_date = order.get("createdDate")
        for p in order.get("productsData", []):
            rows.append({
                "product_name": p.get("productName"),  # <-- changed from sku
                "category": p.get("productCategory"),
                "sale_date": sale_date,
                "weight": extract_weight(p)
            })

    df = pd.DataFrame(rows)

    if df.empty:
        return {"message": "No data found for this company"}

    df["sale_date"] = pd.to_datetime(
        df["sale_date"],
        format="%d-%m-%Y %I:%M:%S %p",
        errors="coerce"
    )

    TODAY = df["sale_date"].max()

    features = df.groupby(["product_name", "category"]).agg(  # <-- changed from sku
        last_sale=("sale_date", "max"),
        sales_count=("sale_date", "count"),
        avg_weight=("weight", "mean")
    ).reset_index()

    features["days_since_last_sale"] = (
        TODAY - features["last_sale"]
    ).dt.days

    def time_status(days):
        if days > LONG_TERM_DAYS:
            return "DEAD"
        if days <= TRENDING_DAYS:
            return "TRENDING"
        if days > UPCOMING_DAYS:
            return "UPCOMING_DEAD"
        return "NORMAL"

    features["time_status"] = features["days_since_last_sale"].apply(time_status)

    category_summary = features.groupby("category").agg(
        total_products=("product_name", "count"),  # <-- changed from sku
        dead_stock=("time_status", lambda x: (x == "DEAD").sum()),
        trending_stock=("time_status", lambda x: (x == "TRENDING").sum()),
        upcoming_dead_stock=("time_status", lambda x: (x == "UPCOMING_DEAD").sum())
    ).reset_index()

    TOTAL_AVG_WEIGHT = features["avg_weight"].mean()

    return {
        "company": companyName,
        "time_based_analysis": {
            "dead_stock_products": features.loc[features["time_status"] == "DEAD", "product_name"].tolist(),
            "trending_stock_products": features.loc[features["time_status"] == "TRENDING", "product_name"].tolist(),
            "upcoming_dead_stock_products": features.loc[
                features["time_status"] == "UPCOMING_DEAD", "product_name"
            ].tolist()
        },
        "weight_based_analysis": {
            "total_average_weight_gm": round(TOTAL_AVG_WEIGHT, 2) if pd.notna(TOTAL_AVG_WEIGHT) else None
        },
        "category_summary": category_summary.to_dict(orient="records")
    }

# ==================================================
# DIRECT DYNAMIC API (FINAL)
# ==================================================
@app.route("/")
def home():
    return {
        "usage": "/<companyName>",
        "example": "/dhavalDoris"
    }

@app.route("/<companyName>", methods=["GET"])
def analyze_stock(companyName):
    try:
        return jsonify(run_analysis(companyName))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ==================================================
# RUN SERVER
# ==================================================
if __name__ == "__main__":
    app.run()

