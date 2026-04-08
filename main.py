from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
import mysql.connector

# ─── APP ──────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="DataGov Catalog API",
    description="Database application for exploring US government datasets. Built by Farida Hesham Amer - 900241699",
    version="1.0"
)

# ─── DB CONFIG ────────────────────────────────────────────────────────────────
import os

DB_CONFIG = {
    "host":     os.environ.get("DB_HOST", "sql7.freesqldatabase.com"),
    "user":     os.environ.get("DB_USER", "sql7821460"),
    "password": os.environ.get("DB_PASSWORD", ""),
    "database": os.environ.get("DB_NAME", "sql7821460"),
    "port":     3306,
    "charset":  "utf8mb4",
}

def get_conn():
    return mysql.connector.connect(**DB_CONFIG)

def query(sql, params=()):
    conn   = get_conn()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(sql, params)
    result = cursor.fetchall()
    cursor.close()
    conn.close()
    return result

def execute(sql, params=()):
    conn   = get_conn()
    cursor = conn.cursor()
    cursor.execute(sql, params)
    conn.commit()
    cursor.close()
    conn.close()

# ─── MODELS ───────────────────────────────────────────────────────────────────
class UserRegister(BaseModel):
    email:     str
    username:  str
    gender:    Optional[str] = None
    birthdate: Optional[str] = None
    country:   Optional[str] = None

class UsageAdd(BaseModel):
    email:        str
    identifier:   str
    project_name: str

# ─── 1. REGISTER USER ─────────────────────────────────────────────────────────
@app.post("/users/register", summary="Register User", tags=["Users"])
def register_user(user: UserRegister):
    try:
        execute(
            "INSERT INTO `User` (email, username, gender, birthdate, country) VALUES (%s,%s,%s,%s,%s)",
            (user.email, user.username, user.gender, user.birthdate, user.country)
        )
        return {"message": f"User '{user.username}' registered successfully!"}
    except mysql.connector.Error as e:
        raise HTTPException(status_code=400, detail=str(e))

# ─── 2. ADD USAGE ─────────────────────────────────────────────────────────────
@app.post("/usage/add", summary="Add Usage", tags=["Usage"])
def add_usage(usage: UsageAdd):
    try:
        execute(
            "INSERT INTO DataUsage (identifier, email, project_name) VALUES (%s,%s,%s)",
            (usage.identifier, usage.email, usage.project_name)
        )
        return {"message": "Usage added successfully!"}
    except mysql.connector.Error as e:
        raise HTTPException(status_code=400, detail=str(e))

# ─── 3. VIEW USER USAGE ───────────────────────────────────────────────────────
@app.get("/usage/{user_email}", summary="Get User Usage", tags=["Usage"])
def get_user_usage(user_email: str):
    results = query("""
        SELECT du.identifier, d.dataset_name, du.project_name, p.project_category
        FROM DataUsage du
        JOIN Dataset d ON du.identifier = d.identifier
        JOIN Project p ON du.project_name = p.project_name
        WHERE du.email = %s
    """, (user_email,))
    if not results:
        raise HTTPException(status_code=404, detail="No usage found for this user.")
    return results

# ─── 4. DATASETS BY ORG TYPE ──────────────────────────────────────────────────
@app.get("/datasets/by-org-type/{org_type}", summary="Datasets By Org Type", tags=["Datasets"])
def datasets_by_org_type(org_type: str):
    results = query("""
        SELECT d.dataset_name, d.identifier, d.topic, d.access_level, o.name AS org_name
        FROM Dataset d
        JOIN Organization o ON d.contact_email = o.contact_email
        WHERE o.organization_type = %s
        LIMIT 100
    """, (org_type,))
    if not results:
        raise HTTPException(status_code=404, detail="No datasets found for this organization type.")
    return results

# ─── 5. TOP 5 ORGANIZATIONS ───────────────────────────────────────────────────
@app.get("/organizations/top", summary="Top Organizations", tags=["Organizations"])
def top_organizations():
    results = query("""
        SELECT o.name, o.organization_type, COUNT(d.identifier) AS dataset_count
        FROM Organization o
        JOIN Dataset d ON o.contact_email = d.contact_email
        GROUP BY o.contact_email, o.name, o.organization_type
        ORDER BY dataset_count DESC
        LIMIT 5
    """)
    return results

# ─── 6. DATASETS BY FORMAT ────────────────────────────────────────────────────
@app.get("/datasets/by-format/{format}", summary="Datasets By Format", tags=["Datasets"])
def datasets_by_format(format: str):
    results = query("""
        SELECT DISTINCT d.dataset_name, d.identifier, d.topic, d.access_level
        FROM Dataset d
        JOIN Dataset_FileFormat f ON d.identifier = f.identifier
        WHERE f.name = %s
        LIMIT 100
    """, (format,))
    if not results:
        raise HTTPException(status_code=404, detail="No datasets found for this format.")
    return results

# ─── 7. DATASETS BY TAG ───────────────────────────────────────────────────────
@app.get("/datasets/by-tag/{tag}", summary="Datasets By Tag", tags=["Datasets"])
def datasets_by_tag(tag: str):
    results = query("""
        SELECT d.dataset_name, d.identifier, d.topic, d.access_level
        FROM Dataset d
        JOIN Associated_To at ON d.identifier = at.identifier
        WHERE at.tag_name LIKE %s
        LIMIT 100
    """, (f"%{tag}%",))
    if not results:
        raise HTTPException(status_code=404, detail="No datasets found for this tag.")
    return results

# ─── 8. DATASET COUNTS ────────────────────────────────────────────────────────
@app.get("/datasets/counts", summary="Dataset Counts", tags=["Statistics"])
def dataset_counts():
    by_org = query("""
        SELECT o.name AS label, COUNT(d.identifier) AS total
        FROM Organization o JOIN Dataset d ON o.contact_email = d.contact_email
        GROUP BY o.name ORDER BY total DESC LIMIT 15
    """)
    by_topic = query("""
        SELECT COALESCE(topic,'Unknown') AS label, COUNT(*) AS total
        FROM Dataset GROUP BY topic ORDER BY total DESC LIMIT 15
    """)
    by_format = query("""
        SELECT COALESCE(f.name,'Unknown') AS label, COUNT(DISTINCT d.identifier) AS total
        FROM Dataset d LEFT JOIN Dataset_FileFormat f ON d.identifier = f.identifier
        GROUP BY f.name ORDER BY total DESC LIMIT 15
    """)
    by_org_type = query("""
        SELECT COALESCE(o.organization_type,'Unknown') AS label, COUNT(d.identifier) AS total
        FROM Organization o JOIN Dataset d ON o.contact_email = d.contact_email
        GROUP BY o.organization_type ORDER BY total DESC
    """)
    return {
        "by_organization": by_org,
        "by_topic":        by_topic,
        "by_format":       by_format,
        "by_org_type":     by_org_type
    }

# ─── 9. TOP 5 DATASETS BY USERS ───────────────────────────────────────────────
@app.get("/datasets/top-used", summary="Top Datasets", tags=["Statistics"])
def top_datasets():
    results = query("""
        SELECT d.dataset_name, d.identifier, d.topic, COUNT(du.email) AS user_count
        FROM Dataset d
        JOIN DataUsage du ON d.identifier = du.identifier
        GROUP BY d.identifier, d.dataset_name, d.topic
        ORDER BY user_count DESC
        LIMIT 5
    """)
    return results

# ─── 10. USAGE DISTRIBUTION BY PROJECT TYPE ───────────────────────────────────
@app.get("/usage/distribution", summary="Usage Distribution", tags=["Statistics"])
def usage_distribution():
    results = query("""
        SELECT p.project_category, COUNT(du.identifier) AS usage_count
        FROM DataUsage du
        JOIN Project p ON du.project_name = p.project_name
        GROUP BY p.project_category
        ORDER BY usage_count DESC
    """)
    return results

# ─── 11. TOP 10 TAGS BY PROJECT TYPE ─────────────────────────────────────────
@app.get("/tags/top-by-project", summary="Top Tags", tags=["Statistics"])
def top_tags_by_project():
    categories = ["Analytics", "Machine Learning", "Field Research"]
    results    = {}
    for cat in categories:
        tags = query("""
            SELECT at.tag_name, COUNT(*) AS tag_count
            FROM DataUsage du
            JOIN Project p ON du.project_name = p.project_name
            JOIN Associated_To at ON du.identifier = at.identifier
            WHERE p.project_category = %s
            GROUP BY at.tag_name
            ORDER BY tag_count DESC
            LIMIT 10
        """, (cat,))
        results[cat] = tags
    return results
