
import os
import json
import uuid
import base64
import secrets
from pathlib import Path
from urllib.parse import quote

import requests
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="ARTA SUITES Admin API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://ariawultor698-oss.github.io"
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Admin-Key"],
)

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
ADMIN_KEY = os.getenv("ADMIN_KEY")
GITHUB_REPO = "ariawultor698-oss/arta-suites"
GITHUB_BRANCH = "main"
DATA_FILE = "data/listings.json"

API_BASE = f"https://api.github.com/repos/{GITHUB_REPO}"


def github_headers():
    if not GITHUB_TOKEN:
        raise HTTPException(500, "GITHUB_TOKEN is not configured")

    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def check_admin(key):
    if not ADMIN_KEY:
        raise HTTPException(500, "ADMIN_KEY is not configured")

    if not key or not secrets.compare_digest(key, ADMIN_KEY):
        raise HTTPException(401, "Invalid admin key")


def github_request(method, path, **kwargs):
    url = f"{API_BASE}/contents/{quote(path, safe='/')}"
    response = requests.request(
        method,
        url,
        headers=github_headers(),
        timeout=30,
        **kwargs,
    )

    if response.status_code not in (200, 201):
        raise HTTPException(
            502,
            f"GitHub error: {response.status_code} - {response.text[:300]}",
        )

    return response.json()


def read_listings():
    url = f"{API_BASE}/contents/{DATA_FILE}"
    response = requests.get(
        url,
        headers=github_headers(),
        params={"ref": GITHUB_BRANCH},
        timeout=30,
    )

    if response.status_code == 404:
        return [], None

    if response.status_code != 200:
        raise HTTPException(502, "Could not read listings from GitHub")

    result = response.json()
    content = base64.b64decode(result["content"]).decode("utf-8")
    return json.loads(content), result["sha"]


def save_listings(listings, sha=None):
    content = json.dumps(
        listings,
        ensure_ascii=False,
        indent=2,
    )

    payload = {
        "message": "Update ARTA SUITES listings",
        "content": base64.b64encode(
            content.encode("utf-8")
        ).decode("ascii"),
        "branch": GITHUB_BRANCH,
    }

    if sha:
        payload["sha"] = sha

    github_request("PUT", DATA_FILE, json=payload)


@app.get("/")
def home():
    return {"status": "online", "name": "ARTA SUITES API"}


@app.get("/api/listings")
def get_listings():
    listings, _ = read_listings()
    return listings


@app.post("/api/listings")
def create_listing(
    title: str = Form(...),
    property_type: str = Form("سوئیت"),
    address: str = Form(...),
    area: str = Form(""),
    capacity: str = Form(""),
    normal_price: str = Form(""),
    weekend_price: str = Form(""),
    holiday_price: str = Form(""),
    extra_price: str = Form(""),
    features: str = Form(""),
    description: str = Form(""),
    phone: str = Form(""),
    whatsapp: str = Form(""),
    photos: list[UploadFile] = File(...),
    x_admin_key: str = Header(None),
):
    check_admin(x_admin_key)

    if len(photos) > 10:
        raise HTTPException(400, "Maximum 10 photos allowed")

    listing_id = uuid.uuid4().hex[:12]
    image_paths = []

    for photo in photos:
        suffix = Path(photo.filename or "").suffix.lower()

        if suffix not in [".jpg", ".jpeg", ".png", ".webp"]:
            raise HTTPException(400, "Unsupported image format")

        image_data = photo.file.read()

        if len(image_data) > 8 * 1024 * 1024:
            raise HTTPException(400, "Each image must be under 8 MB")

        image_path = (
            f"images/listings/{listing_id}/"
            f"{uuid.uuid4().hex}{suffix}"
        )

        github_request(
            "PUT",
            image_path,
            json={
                "message": f"Upload listing image {listing_id}",
                "content": base64.b64encode(image_data).decode("ascii"),
                "branch": GITHUB_BRANCH,
            },
        )

        image_paths.append(image_path)

    listing = {
        "id": listing_id,
        "title": title,
        "property_type": property_type,
        "address": address,
        "area": area,
        "capacity": capacity,
        "normal_price": normal_price,
        "weekend_price": weekend_price,
        "holiday_price": holiday_price,
        "extra_price": extra_price,
        "features": [
            item.strip() for item in features.split(",") if item.strip()
        ],
        "description": description,
        "phone": phone,
        "whatsapp": whatsapp,
        "images": image_paths,
    }

    listings, sha = read_listings()
    listings.append(listing)
    save_listings(listings, sha)

    return {
        "status": "published",
        "message": "Listing saved to GitHub",
        "listing": listing,
    }
