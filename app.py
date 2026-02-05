from flask import Flask, jsonify, redirect
import pandas as pd
import requests
import re

app = Flask(__name__)

# ==================================================
# CONFIG
# ==================================================
API_URL = "https://us-central1-rfid-stock-pro.cloudfunctions.net/cloudFunctionsApi/api/sell/dhavalDoris"

TRENDING_DAYS = 45
LONG_TERM_DAYS = 365
UPCOMING_DAYS = 90

# ==================================================
# LOAD DATA
# ==================================================
def load_data():
    res = requests.get(API_URL, timeout=30)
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
# CORE LOGIC
# ==================================================
def run_analysis():
    api_data = load_data()
    rows = []

    for order in api_data.get("data", []):
        sale_date = order.get("createdDate")
        for p in order.get("productsData", []):
            rows.append({
                "sku": p.get("sku"),
                "category": p.get("productCategory"),
                "sale_date": sale_date,
                "weight": extract_weight(p)
            })

    df = pd.DataFrame(rows)

    if df.empty:
        return {}

    df["sale_date"] = pd.to_datetime(
        df["sale_date"],
        format="%d-%m-%Y %I:%M:%S %p",
        errors="coerce"
    )

    TODAY = df["sale_date"].max()

    features = df.groupby(["sku", "category"]).agg(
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

    dead_skus = features.loc[features["time_status"] == "DEAD", "sku"].tolist()
    trending_skus = features.loc[features["time_status"] == "TRENDING", "sku"].tolist()
    upcoming_dead_skus = features.loc[
        features["time_status"] == "UPCOMING_DEAD", "sku"
    ].tolist()

    category_summary = features.groupby("category").agg(
        total_skus=("sku", "count"),
        dead_stock=("time_status", lambda x: (x == "DEAD").sum()),
        trending_stock=("time_status", lambda x: (x == "TRENDING").sum()),
        upcoming_dead_stock=("time_status", lambda x: (x == "UPCOMING_DEAD").sum())
    ).reset_index()

    TOTAL_AVG_WEIGHT = features["avg_weight"].mean()

    def weight_status(row):
        if pd.isna(row["avg_weight"]):
            return "UNKNOWN"
        if row["avg_weight"] >= TOTAL_AVG_WEIGHT and row["days_since_last_sale"] > LONG_TERM_DAYS:
            return "WEIGHT_DEAD"
        if row["avg_weight"] < TOTAL_AVG_WEIGHT and row["days_since_last_sale"] <= TRENDING_DAYS:
            return "WEIGHT_TRENDING"
        return "NORMAL"

    features["weight_status"] = features.apply(weight_status, axis=1)

    heavy_dead_weight_skus = features.loc[
        features["weight_status"] == "WEIGHT_DEAD", "sku"
    ].tolist()

    light_trending_weight_skus = features.loc[
        features["weight_status"] == "WEIGHT_TRENDING", "sku"
    ].tolist()

    return {
        "time_based_analysis": {
            "dead_stock_skus": dead_skus,
            "trending_stock_skus": trending_skus,
            "upcoming_dead_stock_skus": upcoming_dead_skus
        },
        "weight_based_analysis": {
            "total_average_weight_gm": round(TOTAL_AVG_WEIGHT, 2) if pd.notna(TOTAL_AVG_WEIGHT) else None,
            "heavy_dead_skus": heavy_dead_weight_skus,
            "light_trending_skus": light_trending_weight_skus
        },
        "category_summary": category_summary.to_dict(orient="records")
    }

# ==================================================
# API ENDPOINT
# ==================================================
@app.route("/", methods=["GET"])
def home():
    return redirect("/analyze-stock", code=302)


@app.route("/analyze-stock", methods=["GET"])
def analyze_stock():
    try:
        return jsonify(run_analysis())
    except Exception as e:
        return jsonify({"error": str(e)}), 500
        
@app.route("/analyze-stock-dynamic", methods=["GET"])
def analyze_stock_dynamic():
    company_name = request.args.get("companyName")

    if not company_name:
        return jsonify({
            "error": "companyName required",
            "example": "/analyze-stock-dynamic?companyName=dhavalDoris"
        }), 400

    # 🔹 DATABASE QUERY (example data)
    fake_db = [
        {"companyName": "dhavalDoris", "price": 1200, "signal": "BUY"},
        {"companyName": "TCS", "price": 3800, "signal": "SELL"}
    ]

    company_data = next(
        (c for c in fake_db if c["companyName"].lower() == company_name.lower()),
        None
    )

    if not company_data:
        return jsonify({"error": "Company not found"}), 404

    return jsonify(company_data)

# ==================================================
# RUN SERVER
# ==================================================
if __name__ == "__main__":

    app.run(debug=True)
