import hashlib
import json
import math
import re
import threading
from collections import Counter
from datetime import datetime

from flask import Blueprint, request, jsonify

from __init__ import db
from api.user import limiter
from api.resources import load_resources
from api.media_hub import load_media_articles
from model.calendar import Event

vector_search_api = Blueprint('vector_search_api', __name__, url_prefix='/api/search')


class SearchVector(db.Model):
    """Lightweight SQL-backed vector store for semantic cosine-similarity search."""
    __tablename__ = 'ncsncf_search_vectors'

    id = db.Column(db.Integer, primary_key=True)
    scope = db.Column(db.String(32), nullable=False, index=True)  # resources | media | events
    doc_key = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(160), nullable=True)
    title = db.Column(db.String(255), nullable=False)
    content_text = db.Column(db.Text, nullable=False)
    payload_json = db.Column(db.Text, nullable=False, default='{}')
    vector_json = db.Column(db.Text, nullable=False, default='{}')
    fingerprint = db.Column(db.String(64), nullable=False, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


STOP_WORDS = {
    'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from', 'has',
    'in', 'is', 'it', 'of', 'on', 'or', 'that', 'the', 'to', 'was', 'with',
    'your', 'you', 'our', 'we', 'this', 'their', 'they', 'who', 'can', 'how',
}

# Domain semantic concept groups for NCSNCF (bridges everyday language to resource/media terms)
CONCEPT_GROUPS = [
    ("housing", "apartment home live living rent independent residence villa de vida monte vista hud section 8 shelter roommate"),
    ("transportation", "bus ride transit shuttle paratransit wheelchair lift mts nctd ivt drive commute carpool"),
    ("sports", "softball baseball game athletics team practice special olympics poway padres heroes tournament championship"),
    ("media", "movie film documentary video watch screening premiere vimeo youtube playing with heart interview news article press"),
    ("caregiver", "parent family respite retreat getaway break stress rest support mom dad sibling guardian"),
    ("employment", "job work career hire hiring business vocational workplace dor rehabilitation resume"),
    ("education", "school college adult learning class life skills training transition post-secondary workshop"),
    ("benefits", "money financial aid medi-cal medicaid ihss calfresh food stamps snap groceries ssi regional center sdrc"),
    ("safety", "emergency wildfire power outage shutoff generator wandering missing police sheriff fire medical alert fall"),
    ("legal", "conservatorship supported decision making rights advocacy disability probate court immigration legal hotline"),
    ("social", "friends club party bowling pizza karaoke bbq gathering community picnic unified social club poway pass"),
    ("conditions", "autism down syndrome cerebral palsy developmental intellectual disability idd special needs"),
]


def _expand_semantics(text):
    lower = (text or '').lower()
    extras = []
    for concept_name, keywords in CONCEPT_GROUPS:
        tokens = keywords.split()
        if concept_name in lower or any(tok in lower for tok in tokens if len(tok) >= 4):
            extras.append(f"{concept_name} {keywords}")
    return f"{text} {' '.join(extras)}".strip()


def _tokenize_words(text):
    raw_words = re.findall(r'[a-z0-9]+', (text or '').lower())
    words = [w for w in raw_words if len(w) >= 2 and w not in STOP_WORDS]
    bigrams = [f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1)]
    return words + bigrams


def _tokenize_chars(text):
    cleaned = re.sub(r'[^a-z0-9 ]+', ' ', (text or '').lower())
    grams = []
    for word in cleaned.split():
        if len(word) < 3:
            continue
        padded = f"^{word}$"
        for i in range(len(padded) - 2):
            grams.append(padded[i:i + 3])
    return grams


def _build_tfidf_vectors(docs_tokens):
    n_docs = len(docs_tokens)
    df = Counter()
    for tokens in docs_tokens:
        for term in set(tokens):
            df[term] += 1

    idf = {term: math.log((n_docs + 1.0) / (count + 1.0)) + 1.0 for term, count in df.items()}
    vectors = []
    for tokens in docs_tokens:
        counts = Counter(tokens)
        vec = {}
        norm_sq = 0.0
        for term, cnt in counts.items():
            weight = (1.0 + math.log(cnt)) * idf.get(term, 1.0)
            vec[term] = weight
            norm_sq += weight * weight
        norm = math.sqrt(norm_sq) or 1.0
        vectors.append({k: v / norm for k, v in vec.items()})
    return idf, vectors


def _vectorize_query(tokens, idf):
    counts = Counter(tokens)
    vec = {}
    norm_sq = 0.0
    for term, cnt in counts.items():
        if term not in idf:
            continue
        weight = (1.0 + math.log(cnt)) * idf[term]
        vec[term] = weight
        norm_sq += weight * weight
    norm = math.sqrt(norm_sq)
    if norm == 0.0:
        return {}
    return {k: v / norm for k, v in vec.items()}


def _dot_sparse(v1, v2):
    if not v1 or not v2:
        return 0.0
    if len(v1) > len(v2):
        v1, v2 = v2, v1
    return sum(val * v2.get(k, 0.0) for k, val in v1.items())


_INDEX_CACHE = {}
_INDEX_LOCK = threading.Lock()


def _collect_documents(scope):
    docs = []
    if scope == 'resources':
        for cat in load_resources():
            cat_name = str(cat.get('category') or '').strip()
            cat_desc = str(cat.get('description') or '').strip()
            for idx, item in enumerate(cat.get('items') or []):
                title = str(item.get('title') or '').strip()
                desc = str(item.get('description') or '').strip()
                phone = str(item.get('phone') or '').strip()
                raw_text = f"{cat_name} {cat_desc} {title} {desc} {phone}".strip()
                docs.append({
                    "doc_key": f"res:{cat_name.lower()}:{idx}:{title.lower()[:60]}",
                    "category": cat_name,
                    "title": title,
                    "raw_text": raw_text,
                    "content_text": _expand_semantics(raw_text),
                    "payload": {
                        "category": cat_name,
                        "category_description": cat_desc,
                        "item": item,
                    },
                })
    elif scope == 'media':
        for idx, item in enumerate(load_media_articles()):
            title = str(item.get('title') or '').strip()
            cat_name = str(item.get('category') or 'Article').strip()
            summary = str(item.get('summary') or '').strip()
            source = str(item.get('source') or '').strip()
            author = str(item.get('author') or '').strip()
            raw_text = f"{title} {cat_name} {source} {author} {summary}".strip()
            docs.append({
                "doc_key": f"media:{item.get('id', idx)}",
                "category": cat_name,
                "title": title,
                "raw_text": raw_text,
                "content_text": _expand_semantics(raw_text),
                "payload": item,
            })
    elif scope == 'events':
        for ev in Event.query.all():
            item = ev.read()
            raw_text = f"{item.get('title', '')} {item.get('category', '')} {item.get('location', '')} {item.get('description', '')}".strip()
            docs.append({
                "doc_key": f"event:{item.get('id')}",
                "category": item.get('category') or 'Other',
                "title": item.get('title') or 'Community Event',
                "raw_text": raw_text,
                "content_text": _expand_semantics(raw_text),
                "payload": item,
            })
    return docs


def _fingerprint_docs(docs):
    canonical = json.dumps(
        [(d["doc_key"], d["title"], d["content_text"]) for d in docs],
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _get_or_build_index(scope):
    docs = _collect_documents(scope)
    if not docs:
        return None

    fp = _fingerprint_docs(docs)
    with _INDEX_LOCK:
        cached = _INDEX_CACHE.get(scope)
        if cached and cached["fingerprint"] == fp:
            return cached

        word_tokens = [_tokenize_words(d["content_text"]) for d in docs]
        char_tokens = [_tokenize_chars(d["raw_text"]) for d in docs]
        word_idf, word_vecs = _build_tfidf_vectors(word_tokens)
        char_idf, char_vecs = _build_tfidf_vectors(char_tokens)

        # Persist L2-normalized vectors in SQL table ncsncf_search_vectors
        try:
            existing_fp = db.session.query(SearchVector.fingerprint).filter_by(scope=scope).first()
            if not existing_fp or existing_fp[0] != fp:
                SearchVector.query.filter_by(scope=scope).delete()
                for idx, d in enumerate(docs):
                    top_terms = sorted(word_vecs[idx].items(), key=lambda kv: kv[1], reverse=True)[:96]
                    compact = {k: round(v, 4) for k, v in top_terms}
                    db.session.add(SearchVector(
                        scope=scope,
                        doc_key=d["doc_key"][:160],
                        category=(d["category"] or '')[:160],
                        title=(d["title"] or '')[:255],
                        content_text=d["content_text"],
                        payload_json=json.dumps(d["payload"], ensure_ascii=False),
                        vector_json=json.dumps(compact, ensure_ascii=False),
                        fingerprint=fp,
                    ))
                db.session.commit()
        except Exception:
            db.session.rollback()

        entry = {
            "fingerprint": fp,
            "docs": docs,
            "word_idf": word_idf,
            "word_vecs": word_vecs,
            "char_idf": char_idf,
            "char_vecs": char_vecs,
        }
        _INDEX_CACHE[scope] = entry
        return entry


@vector_search_api.route('/vector', methods=['GET'])
@limiter.limit("60 per minute")
def vector_search():
    query = (request.args.get('q') or '').strip()
    scope = (request.args.get('scope') or 'resources').strip().lower()
    if scope not in ('resources', 'media', 'events'):
        return jsonify({"message": "scope must be one of: resources, media, events"}), 400

    top_k = min(max(request.args.get('top_k', 50, type=int), 1), 100)

    if not query:
        return jsonify({"scope": scope, "query": "", "mode": "vector", "results": []}), 200

    index = _get_or_build_index(scope)
    if not index:
        return jsonify({"scope": scope, "query": query, "mode": "vector", "results": []}), 200

    expanded_q = _expand_semantics(query)
    q_w = _vectorize_query(_tokenize_words(expanded_q), index["word_idf"])
    q_c = _vectorize_query(_tokenize_chars(query), index["char_idf"])

    scored = []
    for idx, doc in enumerate(index["docs"]):
        sim_w = _dot_sparse(q_w, index["word_vecs"][idx])
        sim_c = _dot_sparse(q_c, index["char_vecs"][idx])
        score = 0.65 * sim_w + 0.35 * sim_c
        if score >= 0.08:
            scored.append((score, doc))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    results = [
        {
            "doc_key": doc["doc_key"],
            "category": doc["category"],
            "title": doc["title"],
            "score": round(score, 4),
            "payload": doc["payload"],
        }
        for score, doc in scored[:top_k]
    ]

    return jsonify({
        "scope": scope,
        "query": query,
        "mode": "vector",
        "results": results,
    }), 200
