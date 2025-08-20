import os
from fastapi import FastAPI, HTTPException, Depends, File, UploadFile, Form
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from typing import Optional, List, Any
from passlib.context import CryptContext
from jose import jwt, JWTError
from datetime import datetime, timedelta
import joblib, pandas as pd, io, json
from pymongo import MongoClient
import gridfs
from bson import ObjectId
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

# JWT configuration
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-key")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/travelplanner")

client = MongoClient(MONGO_URI)

# Try to get default DB; fallback to "travelplanner"
try:
    db = client.get_default_database()
    if db is None:
        db = client["travelplanner"]
except Exception:
    db = client["travelplanner"]
  # uses DB from URI path or 'test'
users_col = db.get_collection("users")
dest_col = db.get_collection("destinations")
exp_col = db.get_collection("experiences")
fs = gridfs.GridFS(db)

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")

app = FastAPI(title="Travel Planner Full")

# Paths and Excel sheets
ROOT = Path(__file__).resolve().parent.parent  # repo root
DATA_XLSX = ROOT / "data" / "india_travel_reco_dataset_enhanced.xlsx"
POIS_SHEET = "POIs"
DISTRICTS_SHEET = "Districts"

def read_excel_safe(path: Path, sheet_name: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Excel not found: {path}")
    return pd.read_excel(path, sheet_name=sheet_name, engine="openpyxl")

# Month utilities
MONTH_NAME = ["January","February","March","April","May","June","July","August","September","October","November","December"]

def normalize_month(m: Optional[str]) -> Optional[str]:
    if not m: return None
    s = str(m).strip()
    if s.isdigit():
        i = max(1, min(12, int(s)))
        return MONTH_NAME[i-1]
    for name in MONTH_NAME:
        if name.lower().startswith(s.lower()[:3]):
            return name
    return s.capitalize()

def month_in_best(user_month: Optional[str], best_text: Optional[str]) -> bool:
    if not user_month or not best_text or ("all year" in str(best_text).lower()):
        return True
    um = normalize_month(user_month)
    head = str(best_text)
    months = {m[:3].title(): i+1 for i, m in enumerate(MONTH_NAME)}
    parts = [p.strip() for p in head.replace(",", " ").split() if p.strip()]
    if "–" in head or "-" in head:
        sep = "–" if "–" in head else "-"
        a, b = [p.strip()[:3].title() for p in head.split(sep)[:2]]
        ai, bi, ui = months.get(a), months.get(b), months.get(um[:3])
        if not ai or not bi or not ui:
            return True
        if ai <= bi:
            return ai <= ui <= bi
        return ui >= ai or ui <= bi
    shorts = {p[:3].title() for p in parts if p[:3].isalpha()}
    return um[:3] in shorts if shorts else True

# CORS for frontend dev server (dev-only: allow all origins)
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,  # must be False when allow_origins is "*"
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load models if present
MODEL_BUDGET_PATH = os.path.join(os.path.dirname(__file__), "..", "models", "budget_model.joblib")
MODEL_MOOD_PATH = os.path.join(os.path.dirname(__file__), "..", "models", "mood_model.joblib")

budget_model = None
model_feature_cols = None
mood_model_bundle = None

if os.path.exists(MODEL_BUDGET_PATH):
    try:
        mod = joblib.load(MODEL_BUDGET_PATH)
        budget_model = mod.get("model", mod)
        model_feature_cols = mod.get("feature_columns", None)
    except Exception as e:
        print("Failed load budget model:", e)

if os.path.exists(MODEL_MOOD_PATH):
    try:
        mood_model_bundle = joblib.load(MODEL_MOOD_PATH)
    except Exception as e:
        print("Failed load mood model:", e)

# Locations cache built from Excel for dropdowns
LOCATION_CACHE = {"states": [], "cities_by_state": {}}

def load_locations():
    df = read_excel_safe(DATA_XLSX, DISTRICTS_SHEET)
    cols = {c.lower().strip(): c for c in df.columns}
    state_col = cols.get("state") or next((v for k, v in cols.items() if "state" in k), None)
    city_col = cols.get("city") or next((v for k, v in cols.items() if "city" in k), None)
    district_col = cols.get("district") or next((v for k, v in cols.items() if "district" in k), None)
    if not state_col:
        LOCATION_CACHE["states"] = []
        LOCATION_CACHE["cities_by_state"] = {}
        return
    states = (
        df[state_col]
        .dropna().astype(str).str.strip().drop_duplicates().sort_values().tolist()
    )
    by_state = {}
    for st, grp in df.groupby(state_col):
        st_key = str(st).strip()
        if not st_key:
            continue
        items = []
        if city_col and city_col in grp.columns:
            items = (
                grp[city_col].dropna().astype(str).str.strip().drop_duplicates().sort_values().tolist()
            )
            if not items and district_col and district_col in grp.columns:
                items = (
                    grp[district_col].dropna().astype(str).str.strip().drop_duplicates().sort_values().tolist()
                )
        else:
            items = (
                grp[district_col].dropna().astype(str).str.strip().drop_duplicates().sort_values().tolist()
                if district_col in grp.columns else []
            )
        by_state[st_key] = items
    LOCATION_CACHE["states"] = states
    LOCATION_CACHE["cities_by_state"] = by_state

try:
    load_locations()
except Exception as e:
    print("Locations load failed:", e)

@app.get("/api/locations/states")
def api_states():
    if not LOCATION_CACHE["states"]:
        load_locations()
    return LOCATION_CACHE["states"]

@app.get("/api/locations/cities")
def api_cities(state: str):
    if not LOCATION_CACHE["cities_by_state"]:
        load_locations()
    return [{"city": c, "district": None} for c in LOCATION_CACHE["cities_by_state"].get(state, [])]

@app.post("/api/locations/reload")
def api_reload_locations():
    load_locations()
    return {"states_count": len(LOCATION_CACHE["states"])}

# Derive sub-categories from Mood_Tags based on selected moods
class SubcatReq(BaseModel):
    moods: Optional[List[str]] = None
    state: Optional[str] = None
    city: Optional[str] = None

@app.post("/api/moods/subcategories")
def api_subcategories(req: SubcatReq):
    df = read_excel_safe(DATA_XLSX, POIS_SHEET)
    # Flexible column names
    def col(n: str) -> str:
        for c in df.columns:
            if c.lower().strip() == n.lower().strip():
                return c
        return n
    c_state = col("State"); c_city = col("City"); c_mood = col("Mood_Tags")
    # Prefer the dataset 'Subcategory' column; fallback to 'Category'
    subcat_col = None
    for c in df.columns:
        if str(c).strip().lower() == "subcategory":
            subcat_col = c
            break
    if subcat_col is None:
        for c in df.columns:
            if str(c).strip().lower() == "category":
                subcat_col = c
                break

    f = df.copy()
    if req.state:
        f = f[f[c_state].astype(str).str.strip() == str(req.state).strip()]
    if req.city:
        f = f[f[c_city].astype(str).str.strip() == str(req.city).strip()]

    # If moods selected, keep only rows that have any of the selected moods
    base = {str(m).strip().lower() for m in (req.moods or []) if str(m).strip()}
    if base:
        def has_any(row):
            tags = [m.strip().lower() for m in str(row.get(c_mood, "")).split(",") if m.strip()]
            return any(b in t or t in b for t in tags for b in base)
        f2 = f[f.apply(has_any, axis=1)]
        if not f2.empty:
            f = f2

    # Build subcategory list from dataset values (Subcategory preferred)
    from collections import Counter
    cnt = Counter()
    if subcat_col:
        for _, r in f.iterrows():
            v = str(r.get(subcat_col, "")).strip()
            if v:
                cnt[v] += 1
    # Unique and sorted (case-insensitive), preserving dataset casing by most frequent
    if not cnt:
        return []
    # Build canonical by lower-case, pick the most frequent casing
    by_lower = {}
    for name, c in cnt.items():
        key = name.strip()
        low = key.lower()
        if not key:
            continue
        if low not in by_lower or cnt[by_lower[low]] < c:
            by_lower[low] = key
    subcats = sorted(by_lower.values(), key=lambda s: s.lower())
    return subcats

# List all unique Mood_Tags from dataset (exact values)
@app.get("/api/moods/tags")
def api_mood_tags():
    df = read_excel_safe(DATA_XLSX, POIS_SHEET)
    def col(n: str) -> str:
        for c in df.columns:
            if c.lower().strip() == n.lower().strip():
                return c
        return n
    c_mood = col("Mood_Tags")
    tags = set()
    for _, r in df.iterrows():
        parts = [m.strip() for m in str(r.get(c_mood, "")).split(",") if m and str(m).strip()]
        tags.update(parts)
    out = sorted(tags)
    return out

# Utility: create JWT token
def create_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=8)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_token(token: str):
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except JWTError:
        return None

# User models
class UserCreate(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None

class UserOut(BaseModel):
    id: str
    email: EmailStr
    name: Optional[str] = None
    role: str

# Auth endpoints
@app.post("/api/auth/register", response_model=UserOut)
def register(u: UserCreate):
    if users_col.find_one({"email": u.email}):
        raise HTTPException(400, "User already exists")
    pw_hash = pwd_ctx.hash(u.password)
    user = {"email": u.email, "password_hash": pw_hash, "name": u.name or "", "role": "user", "created_at": datetime.utcnow()}
    res = users_col.insert_one(user)
    return {"id": str(res.inserted_id), "email": u.email, "name": u.name, "role": "user"}

@app.post("/api/auth/token")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = users_col.find_one({"email": form_data.username})
    if not user or not pwd_ctx.verify(form_data.password, user.get("password_hash","")):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_token({"sub": str(user["_id"]), "email": user["email"], "role": user.get("role","user")})
    return {"access_token": token, "token_type": "bearer"}

def get_current_user(token: str = Depends(oauth2_scheme)):
    payload = verify_token(token)
    if not payload:
        raise HTTPException(401, "Invalid token")
    user = users_col.find_one({"_id": ObjectId(payload.get("sub"))})
    if not user:
        raise HTTPException(401, "User not found")
    user["id"] = str(user["_id"])
    return user

# Destinations endpoints (CRUD) - admin protected for create/update/delete
@app.get("/api/destinations")
def list_destinations(state: Optional[str] = None, city: Optional[str] = None, mood: Optional[str] = None):
    q = {}
    if state: q["State"] = state
    if city: q["City"] = city
    docs = list(dest_col.find(q).limit(100))
    for d in docs:
        d["id"] = str(d["_id"])
        d.pop("_id", None)
    return docs

# Admin: list users (admin only)
@app.get("/api/admin/users")
def list_users_admin(user=Depends(get_current_user)):
    # If no admin exists yet, temporarily allow any authenticated user to view users
    if users_col.count_documents({"role": "admin"}) > 0 and user.get("role") != "admin":
        raise HTTPException(403, "Admin only")
    docs = list(users_col.find({}, {"password_hash": 0}))
    out = []
    for u in docs:
        out.append({
            "id": str(u.get("_id")),
            "email": u.get("email"),
            "name": u.get("name", ""),
            "role": u.get("role", "user"),
            "created_at": u.get("created_at")
        })
    return out

# One-time bootstrap: promote the first authenticated user to admin if no admin exists yet
@app.post("/api/setup/make-me-admin")
def make_me_admin(user=Depends(get_current_user)):
    # Only allow if no admin exists yet
    if users_col.count_documents({"role": "admin"}) == 0:
        users_col.update_one({"_id": user["_id"]}, {"$set": {"role": "admin"}})
        return {"status": "ok", "role": "admin"}
    raise HTTPException(403, "Admin already exists")

@app.get("/api/destinations/{dest_id}")
def get_destination(dest_id: str):
    d = dest_col.find_one({"_id": ObjectId(dest_id)})
    if not d: raise HTTPException(404, "Not found")
    d["id"] = str(d["_id"]); d.pop("_id", None)
    return d

@app.post("/api/admin/destinations")
def create_destination(payload: dict, user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin only")
    res = dest_col.insert_one(payload)
    return {"id": str(res.inserted_id)}

@app.put("/api/admin/destinations/{dest_id}")
def update_destination(dest_id: str, payload: dict, user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin only")
    dest_col.update_one({"_id": ObjectId(dest_id)}, {"$set": payload})
    return {"status": "ok"}

@app.delete("/api/admin/destinations/{dest_id}")
def delete_destination(dest_id: str, user=Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin only")
    dest_col.delete_one({"_id": ObjectId(dest_id)})
    return {"status": "deleted"}

# Experiences + file upload (GridFS)
@app.post("/api/experiences")
def upload_experience(destination_id: str = Form(...), text: str = Form(...), files: List[UploadFile] = File(None), user=Depends(get_current_user)):
    uid = user.get("_id") if isinstance(user.get("_id"), ObjectId) else ObjectId(user.get("id"))
    doc = {"user_id": uid, "destination_id": destination_id, "text": text, "created_at": datetime.utcnow(), "files": []}
    if files:
        for f in files:
            raw = f.file.read()
            gid = fs.put(raw, filename=f.filename, contentType=f.content_type, uploaded_by=str(user["_id"]))
            doc["files"].append({"file_id": str(gid), "filename": f.filename, "contentType": f.content_type})
    res = exp_col.insert_one(doc)
    doc["id"] = str(res.inserted_id)
    return doc

@app.get("/api/experiences")
def list_all_experiences():
    docs = list(exp_col.find({}).sort("created_at", -1))
    for d in docs:
        d["id"] = str(d["_id"]); d.pop("_id", None)
        if isinstance(d.get("user_id"), ObjectId):
            d["user_id"] = str(d["user_id"])
    return docs

@app.get("/api/experiences/user")
def list_user_experiences(user=Depends(get_current_user)):
    uid = user.get("_id") if isinstance(user.get("_id"), ObjectId) else ObjectId(user.get("id"))
    pipeline = [
        {"$match": {"user_id": uid}},
        {"$sort": {"created_at": -1, "_id": -1}},
        {"$addFields": {"norm_text": {"$toLower": {"$trim": {"input": {"$ifNull": ["$text", ""]}}}}}},
        {"$group": {
            "_id": {"user_id": "$user_id", "destination_id": "$destination_id", "text": "$norm_text"},
            "doc": {"$first": "$$ROOT"}
        }},
        {"$replaceRoot": {"newRoot": "$doc"}},
        {"$project": {"norm_text": 0}}
    ]
    docs = list(exp_col.aggregate(pipeline))
    for d in docs:
        d["id"] = str(d["_id"]); d.pop("_id", None)
        if isinstance(d.get("user_id"), ObjectId):
            d["user_id"] = str(d["user_id"])
    return docs

@app.delete("/api/experiences/{exp_id}")
def delete_experience(exp_id: str, user=Depends(get_current_user)):
    # Find document
    try:
        oid = ObjectId(exp_id)
    except Exception:
        raise HTTPException(400, "Invalid id")
    doc = exp_col.find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "Not found")
    # Allow only owner or admin
    is_admin = user.get("role") == "admin"
    uid = user.get("_id") if isinstance(user.get("_id"), ObjectId) else ObjectId(user.get("id"))
    if not is_admin and doc.get("user_id") != uid:
        raise HTTPException(403, "Not allowed")

    # Compute normalized key for de-dup set: destination + normalized text (per user)
    dest_id = str(doc.get("destination_id", "")).strip()
    norm_text = str(doc.get("text", "")).strip().lower()

    # Gather all user's docs for same destination and delete ones matching normalized text
    to_delete = []
    for d in exp_col.find({"user_id": uid, "destination_id": dest_id}):
        nt = str(d.get("text", "")).strip().lower()
        if nt == norm_text:
            to_delete.append(d)

    # Fallback: if none matched (edge), delete the single document
    if not to_delete:
        to_delete = [doc]

    deleted = 0
    for d in to_delete:
        # Delete associated files from GridFS (best-effort)
        for f in (d.get("files") or []):
            fid = f.get("file_id")
            if fid:
                try:
                    fs.delete(ObjectId(fid))
                except Exception:
                    pass
        exp_col.delete_one({"_id": d["_id"]})
        deleted += 1

    return {"status": "deleted", "count": deleted}

@app.get("/api/files/{file_id}")
def get_file(file_id: str):
    try:
        g = fs.get(ObjectId(file_id))
        raw = g.read()
        from fastapi.responses import StreamingResponse
        media = getattr(g, "content_type", None) or getattr(g, "contentType", None) or "application/octet-stream"
        headers = {"Content-Disposition": f"inline; filename=\"{getattr(g, 'filename', file_id)}\""}
        return StreamingResponse(io.BytesIO(raw), media_type=media, headers=headers)
    except Exception:
        raise HTTPException(404, "File not found")

# Health check
@app.get("/api/ping")
def ping():
    return {"status": "ok"}

# Prediction endpoint: uses model if available, otherwise rule-based compute

# Simple recommendation directly from Excel POIs sheet
class RecommendReq(BaseModel):
    state: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    month: Optional[str] = None
    nights: int = 3
    traveler_type: Optional[str] = "Solo"
    moods: Optional[List[str]] = None
    subcategory: Optional[str] = None

@app.post("/api/plans/recommend")
def recommend(req: RecommendReq):
    df = read_excel_safe(DATA_XLSX, POIS_SHEET)
    # column mapper
    def col(n: str) -> str:
        for c in df.columns:
            if c.lower().strip() == n.lower().strip():
                return c
        return n
    c_state = col("State"); c_city = col("City"); c_dist = col("District")
    c_bt = col("Best_Time_To_Visit"); c_name = col("POI_Name"); c_id = col("POI_ID")
    c_tr = col("Travel_Cost"); c_st = col("Stay_Cost"); c_fd = col("Food_Cost"); c_ac = col("Activities_Cost")
    c_mood = col("Mood_Tags"); c_safe = col("Safety_Score"); c_rat = col("Rating_Avg"); c_pop = col("Popularity_Score")
    c_rd = col("Recommended_Duration_Nights")
    c_season_best = col("Season_Best")
    c_rating_cnt = col("Rating_Count")
    c_official = col("Official_Website")
    c_gplace = col("Google_Place_ID")
    c_guide = col("Guide_Available")
    c_weather = col("Weather_Score")
    c_sentiment = col("Review_Sentiment") if "Review_Sentiment" in map(str, df.columns) else col("Sentiment")

    # If no filters, show all destinations
    f = df.copy()
    filters = [req.state, req.city, req.district, req.moods, req.subcategory]
    if any(filters):
        if req.state:
            f = f[f[c_state].astype(str).str.strip() == str(req.state).strip()]
        if req.city:
            f = f[f[c_city].astype(str).str.strip() == str(req.city).strip()]
        if req.district:
            f = f[f[c_dist].astype(str).str.strip() == str(req.district).strip()]
        if f.empty:
            return []

    # If subcategory provided, keep only rows whose mood tags include it
    if req.subcategory:
        sc = str(req.subcategory).strip().lower()
        # Prefer exact match on 'Subcategory' column; fallback to 'Category'
        subcat_col = None
        for c in df.columns:
            if str(c).strip().lower() == "subcategory":
                subcat_col = c
                break
        if subcat_col is None:
            for c in df.columns:
                if str(c).strip().lower() == "category":
                    subcat_col = c
                    break
        if subcat_col:
            # Normalize comparisons by stripping spaces and case-insensitive
            normcol = f[subcat_col].astype(str).str.strip().str.lower()
            f = f[normcol == sc]
        else:
            # Last resort: match within Mood_Tags, but dataset has a Subcategory column per inspection
            def has_sub(row):
                tags = [m.strip().lower() for m in str(row.get(c_mood, "")).split(",") if m.strip()]
                return any(sc == t for t in tags)
            f = f[f.apply(has_sub, axis=1)]
        if f.empty:
            return []

    # Strict mood filtering (AND): keep only POIs that include all selected moods.
    def norm_mood(s: str) -> str:
        x = (s or "").strip().lower()
        # Synonyms mapping UI -> dataset
        mapping = {
            "calm": "relaxing",
            "adventure": "adventurous",
        }
        return mapping.get(x, x)

    sel_moods = {norm_mood(m) for m in (req.moods or []) if str(m).strip()}
    if sel_moods and mood_model_bundle is not None:
        # Use ML model to score each POI for selected moods, keep only items predicted to contain all
        pipe = mood_model_bundle.get("pipeline")
        labels = mood_model_bundle.get("labels", [])
        thresholds = mood_model_bundle.get("thresholds", {})

        # Build input with EXACT columns the pipeline was trained on,
        # adding any missing ones with safe defaults to avoid ColumnTransformer errors.
        expected_cat = list(mood_model_bundle.get("cat_cols", []) or [])
        expected_num = list(mood_model_bundle.get("num_cols", []) or [])

        X_ml = pd.DataFrame(index=f.index)
        # Categorical: use text, default empty string
        for c in expected_cat:
            if c in f.columns:
                X_ml[c] = f[c].astype(str)
            else:
                X_ml[c] = ""
        # Numeric: coerce to numeric, default 0.0 (Safety_Score_num defaults to 5.0)
        for c in expected_num:
            if c in f.columns:
                col = pd.to_numeric(f[c], errors="coerce")
                # If entire column is NaN, set to sensible default
                if col.isna().all():
                    X_ml[c] = 5.0 if c == "Safety_Score_num" else 0.0
                else:
                    X_ml[c] = col.fillna(col.median())
            else:
                X_ml[c] = 5.0 if c == "Safety_Score_num" else 0.0

        try:
            Y_scores = pipe.predict_proba(X_ml)  # list of arrays per label in OvR
        except Exception:
            # Fallback to predict (0/1)
            Y_scores = pipe.predict(X_ml)
        # Build mask: for each selected mood, threshold at learned per-label threshold (default 0.5)
        sel = [norm_mood(m) for m in sel_moods]
        # prepare score matrix
        import numpy as np
        if isinstance(Y_scores, list):
            # list length = n_labels, each shape (n_samples,)
            score_mat = np.vstack([arr if arr.ndim == 1 else arr[:,1] for arr in Y_scores]).T
        else:
            # already a 2D array of 0/1
            score_mat = Y_scores
        label_to_idx = {str(lbl).strip().lower(): i for i, lbl in enumerate(labels)}
        keep_mask = np.ones(len(f), dtype=bool)
        for mood in sel:
            idx = label_to_idx.get(mood)
            if idx is None:
                keep_mask &= False
            else:
                col = score_mat[:, idx]
                thr = float(thresholds.get(mood, 0.5))
                keep_mask &= (col >= thr)
        f = f.loc[keep_mask]
        if f.empty:
            return []
    elif sel_moods:
        # No model: strict tag containment
        def has_all(row):
            tags = {norm_mood(m) for m in str(row.get(c_mood, "")).split(",") if str(m).strip()}
            return sel_moods.issubset(tags)
        f = f[f.apply(has_all, axis=1)]
        if f.empty:
            return []

    um = normalize_month(req.month)
    rows = []
    for _, r in f.iterrows():
        # Month suitability instead of filtering out
        is_good_time = month_in_best(um, r.get(c_bt, "")) if um else True
        tr = pd.to_numeric(pd.Series([r.get(c_tr, 0)]), errors="coerce").fillna(0).iloc[0]
        st = pd.to_numeric(pd.Series([r.get(c_st, 0)]), errors="coerce").fillna(0).iloc[0]
        fdv = pd.to_numeric(pd.Series([r.get(c_fd, 0)]), errors="coerce").fillna(0).iloc[0]
        ac = pd.to_numeric(pd.Series([r.get(c_ac, 0)]), errors="coerce").fillna(0).iloc[0]
        per_night = float(tr + st + fdv + ac)
        total = per_night * max(1, int(req.nights or 1))
        moods = [m.strip() for m in str(r.get(c_mood, "")).split(",") if m.strip()]
        # Use normalized names for overlap to reward exact UI selections (e.g., Calm->Relaxing, Adventure->Adventurous)
        row_norm = {norm_mood(m) for m in moods}
        sel_norm = {norm_mood(m) for m in (req.moods or []) if str(m).strip()}
        overlap = len(sel_norm & row_norm)
        rating = float(pd.to_numeric(pd.Series([r.get(c_rat, 0)]), errors="coerce").fillna(0).iloc[0])
        pop = float(pd.to_numeric(pd.Series([r.get(c_pop, 0)]), errors="coerce").fillna(0).iloc[0])
        # Basic sentiment heuristic if no explicit sentiment column
        sentiment_val = str(r.get(c_sentiment, "")).strip()
        sentiment_overall = ("Good" if (sentiment_val and sentiment_val.lower().startswith("g")) or rating >= 3.8 else "Bad")
        score = overlap*2 + rating + pop/10.0 + (1.0 if is_good_time else 0.0)

        rows.append({
            "poi_id": int(pd.to_numeric(pd.Series([r.get(c_id, 0)]), errors="coerce").fillna(0).iloc[0]),
            "poi_name": str(r.get(c_name, "")),
            "per_night_total_cost": int(per_night),
            "total_budget": int(total),
            "month_suitability": "Good" if is_good_time else "Bad",
            "sentiment_overall": sentiment_overall,
            "safety_score": str(r.get(c_safe, "")),
            "mood_tags": ", ".join(moods),
            "recommended_duration_nights": int(pd.to_numeric(pd.Series([r.get(c_rd, 0)]), errors="coerce").fillna(0).iloc[0]),
            "travel_cost": int(tr),
            "stay_cost": int(st),
            "food_cost": int(fdv),
            "activities_cost": int(ac),
            # Additional fields requested
            "Season_Best": r.get(c_season_best, None),
            "Popularity_Score": r.get(c_pop, None),
            "Rating_Avg": rating,
            "Rating_Count": r.get(c_rating_cnt, None),
            "Official_Website": r.get(c_official, None),
            "Google_Place_ID": r.get(c_gplace, None),
            "Guide_Available": r.get(c_guide, None),
            "Weather_Score": r.get(c_weather, None),
            "Best_Time_To_Visit": r.get(c_bt, None),
            "_score": float(score)
        })
    rows.sort(key=lambda x: x["_score"], reverse=True)
    for x in rows:
        x.pop("_score", None)
    return rows[:30]
class PredictReq(BaseModel):
    state: Optional[str] = None
    city: Optional[str] = None
    destination_id: Optional[str] = None
    month: Optional[str] = None
    nights: int = 3
    traveler_type: Optional[str] = None
    moods: Optional[List[str]] = None
    Travel_Cost: Optional[float] = None
    Stay_Cost: Optional[float] = None
    Food_Cost: Optional[float] = None
    Activities_Cost: Optional[float] = None

@app.post("/api/plans/predict")
def predict(req: PredictReq):
    # Rule-based weather prediction by month
    def predict_weather(month):
        # Example: Monsoon months (June–September) = Poor, Winter (Oct–Feb) = Good, Summer (Mar–May) = Moderate
        monsoon = {"June", "July", "August", "September"}
        winter = {"October", "November", "December", "January", "February"}
        summer = {"March", "April", "May"}
        m = normalize_month(month)
        if m in monsoon:
            return "Poor"
        elif m in winter:
            return "Good"
        elif m in summer:
            return "Moderate"
        return "Unknown"

    predicted_weather = predict_weather(req.month)
    # Try to load destination info if provided (MongoDB)
    dest = None
    if req.destination_id:
        try:
            dest = dest_col.find_one({"_id": ObjectId(req.destination_id)})
        except Exception:
            dest = None

    # If no dest from Mongo and state/city provided, fall back to Excel dataset
    excel_row = None
    excel_costs = None
    try:
        if dest is None and (req.state or req.city) and os.path.exists(DATA_XLSX):
            df = pd.read_excel(DATA_XLSX)
            def norm(s: str) -> str:
                return str(s).strip().lower().replace(" ", "").replace("_", "")
            norm_map = {c: norm(c) for c in df.columns}
            state_col = next((c for c, v in norm_map.items() if "state" in v), None)
            city_col = next((c for c, v in norm_map.items() if ("city" in v or "district" in v)), None)
            filt = df
            if state_col and req.state:
                filt = filt[filt[state_col].astype(str).str.strip() == str(req.state).strip()]
            if city_col and req.city:
                filt = filt[filt[city_col].astype(str).str.strip() == str(req.city).strip()]
            if not len(filt):
                # if no exact match, try only by state
                if state_col and req.state:
                    filt = df[df[state_col].astype(str).str.strip() == str(req.state).strip()]
            # find cost-like columns flexibly
            def find_col(keys):
                for c in df.columns:
                    low = c.lower()
                    if all(k in low for k in keys):
                        return c
                return None
            travel_col = find_col(["travel", "cost"]) or find_col(["transport", "cost"]) 
            stay_col = find_col(["stay", "cost"]) or find_col(["hotel", "cost"]) or find_col(["accommodation", "cost"]) 
            food_col = find_col(["food", "cost"]) or find_col(["meal", "cost"]) 
            act_col = find_col(["activit", "cost"]) or find_col(["experience", "cost"]) 
            # compute averages, ignoring non-numeric safely
            def safe_mean(series):
                try:
                    s = pd.to_numeric(series, errors='coerce')
                    val = float(s.dropna().mean()) if len(s.dropna()) else 0.0
                    return val if pd.notna(val) else 0.0
                except Exception:
                    return 0.0
            excel_costs = {
                "Travel_Cost": safe_mean(filt[travel_col]) if travel_col else 0.0,
                "Stay_Cost": safe_mean(filt[stay_col]) if stay_col else 0.0,
                "Food_Cost": safe_mean(filt[food_col]) if food_col else 0.0,
                "Activities_Cost": safe_mean(filt[act_col]) if act_col else 0.0,
            }
            # pick one representative row for details
            if len(filt):
                try:
                    excel_row = filt.iloc[0].to_dict()
                except Exception:
                    excel_row = None
    except Exception as _e:
        # Do not fail the request due to Excel issues; continue with defaults
        pass

    # Determine costs: prefer provided numeric fields, then Mongo dest fields, then Excel averages, else 0
    def get_field(name):
        v = getattr(req, name, None)
        if v is not None:
            return float(v)
        if dest and name in dest:
            try:
                return float(dest.get(name, 0))
            except Exception:
                return 0.0
        if excel_costs and name in excel_costs:
            return float(excel_costs[name] or 0.0)
        return 0.0

    travel = get_field("Travel_Cost"); stay = get_field("Stay_Cost"); food = get_field("Food_Cost"); acts = get_field("Activities_Cost")
    total_daily = travel + stay + food + acts
    total_budget = total_daily * max(1, req.nights)

    # Best time to visit
    time_msg = "Unknown"
    good_time = False
    bt_source = None
    if req.month:
        source = dest if dest else (excel_row if isinstance(excel_row, dict) else None)
        if source:
            bt = source.get("Best_Time_To_Visit") or source.get("Season_Best") or source.get("BestTime") or ""
            if isinstance(bt, list):
                good_time = req.month in bt
            else:
                good_time = str(req.month).lower() in str(bt).lower()
            time_msg = "Good time to visit" if good_time else "Bad time to visit"
            bt_source = "mongo" if dest else "excel"

    # Sentiment
    sentiment = "Unknown"
    if dest and dest.get("Average_Rating") is not None:
        try:
            sentiment = "Good" if float(dest.get("Average_Rating")) >= 3.5 else "Bad"
        except Exception:
            sentiment = "Unknown"
    elif isinstance(excel_row, dict):
        # try common rating-ish fields
        for k in ["Average_Rating", "Rating", "Review_Score"]:
            if k in excel_row and pd.notna(excel_row[k]):
                try:
                    sentiment = "Good" if float(excel_row[k]) >= 3.5 else "Bad"
                except Exception:
                    pass
                break

    # Rule-based safety adjustment by month and traveler type
    def adjust_safety(base_safety, month, traveler_type):
        # Lower safety for monsoon months (June–September)
        monsoon_months = {"June", "July", "August", "September"}
        # Lower safety for Solo and Women travelers
        risk_travelers = {"Solo", "Women"}
        score = base_safety
        if month and normalize_month(month) in monsoon_months:
            score = max(score - 2, 1)
        if traveler_type and traveler_type in risk_travelers:
            score = max(score - 1, 1)
        return score

    # Get base safety score
    base_safety = None
    if dest: base_safety = dest.get("Safety_Score")
    elif isinstance(excel_row, dict): base_safety = excel_row.get("Safety_Score") or excel_row.get("Safety")
    try:
        base_safety = float(base_safety)
    except Exception:
        base_safety = 5.0
    predicted_safety = adjust_safety(base_safety, req.month, req.traveler_type)

    # Model prediction if available
    if budget_model is not None and model_feature_cols is not None:
        import pandas as pd
        row = {}
        for c in model_feature_cols:
            if c == "Travel_Cost": row[c] = travel
            elif c == "Stay_Cost": row[c] = stay
            elif c == "Food_Cost": row[c] = food
            elif c == "Activities_Cost": row[c] = acts
            elif c == "Safety_Score_num":
                s = None
                if dest: s = dest.get("Safety_Score")
                elif isinstance(excel_row, dict): s = excel_row.get("Safety_Score") or excel_row.get("Safety")
                if s is None:
                    s_val = 5.0
                else:
                    try:
                        s_val = float(s)
                    except Exception:
                        txt = str(s).lower()
                        if "high" in txt or "safe" in txt: s_val = 8.0
                        elif "medium" in txt: s_val = 5.0
                        elif "low" in txt: s_val = 2.0
                        else: s_val = 5.0
                row[c] = s_val
            elif c.startswith("Mood__"):
                mn = c.replace("Mood__", "")
                mood_tags = ""
                if dest: mood_tags = str(dest.get("Mood_Tags", ""))
                elif isinstance(excel_row, dict): mood_tags = str(excel_row.get("Mood_Tags", ""))
                row[c] = 1 if mn in (req.moods or []) or (mn in mood_tags) else 0
            else:
                row[c] = 0.0
        X = pd.DataFrame([row])[model_feature_cols]
        pred = float(budget_model.predict(X)[0])
        details = dest or excel_row or {}
        return {
            "predicted_total_budget": pred,
            "predicted_per_day": pred / max(1, req.nights),
            "predicted_safety": predicted_safety,
            "predicted_weather": predicted_weather,
            "time_to_visit": time_msg,
            "review_sentiment": sentiment,
            "details": details,
            "source": "mongo" if dest else ("excel" if excel_row else "computed")
        }
    else:
        details = dest or excel_row or {}
        return {
            "predicted_total_budget": total_budget,
            "predicted_per_day": total_daily,
            "predicted_safety": predicted_safety,
            "predicted_weather": predicted_weather,
            "time_to_visit": time_msg,
            "review_sentiment": sentiment,
            "details": details,
            "source": "mongo" if dest else ("excel" if excel_row else "computed")
        }

# Simple health
@app.get("/health")
def health():
    return {"status":"ok", "model_loaded": budget_model is not None}

# Allow running with: python app.py
if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    # Use import string so reload works
    # Run from the backend folder: `python app.py`
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=True)