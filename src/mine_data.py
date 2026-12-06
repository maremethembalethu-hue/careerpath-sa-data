import itertools
from collections import Counter

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import cross_val_score

from common import (MODEL_FOLDER, OUTPUT_FOLDER, TODAY, go_to_script_folder, load_clean,
                    subjects_in)

summary_lines = []


def say(message=""):
    print(message)
    summary_lines.append(message)



# Frequent subject pairs  

def mine_subject_pairs():
    say("\n Subjects that are mentioned together in admission requirements")
    df = load_clean("admission_requirements")
    if df.empty:
        return say("   (no admission_requirements data yet)")
    baskets = [subjects_in(text) for text in df["requirement_text"]]
    baskets = [b for b in baskets if len(b) >= 2]
    if len(baskets) < 5:
        return say("   (fewer than 5 lines mention 2+ subjects - need more data)")
    pair_counts = Counter()
    for basket in baskets:
        for pair in itertools.combinations(sorted(basket), 2):
            pair_counts[pair] += 1
    rows = [{"subject_a": a, "subject_b": b, "lines_together": n,
             "support_percent": round(100 * n / len(baskets), 1)}
            for (a, b), n in pair_counts.most_common(15)]
    result = pd.DataFrame(rows)
    say(result.to_string(index=False))
    result.to_csv(OUTPUT_FOLDER / "frequent_subject_pairs.csv", index=False)



# K-Means clustering of qualifications

def cluster_qualifications():
    say("\nClusters of similar qualifications (K-Means)")
    df = load_clean("qualifications")
    if len(df) < 20:
        return say("   (need at least 20 qualifications - run the SAQA part of the scraper)")
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    matrix = vectorizer.fit_transform(df["qualification_title"])
    k = int(min(8, max(2, len(df) // 15)))                  # number of groups
    model = KMeans(n_clusters=k, n_init=10, random_state=42).fit(matrix)
    df["cluster"] = model.labels_

    # Describe each cluster by the words with the highest centroid score.
    terms = np.array(vectorizer.get_feature_names_out())
    keywords = {}
    for c in range(k):
        top = model.cluster_centers_[c].argsort()[::-1][:4]
        keywords[c] = ", ".join(terms[top])
    df["cluster_keywords"] = df["cluster"].map(keywords)
    for c in range(k):
        say(f"   cluster {c}: {int((df['cluster'] == c).sum()):>4} qualifications | {keywords[c]}")
    df[["qualification_id", "qualification_title", "nqf_level", "cluster", "cluster_keywords"]].to_csv(
        OUTPUT_FOLDER / "qualification_clusters.csv", index=False)

    # Squash the many TF-IDF columns down to 2 so we can draw them (SVD ~ PCA for text).
    points = TruncatedSVD(n_components=2, random_state=42).fit_transform(matrix)
    plt.figure(figsize=(8, 6))
    plt.scatter(points[:, 0], points[:, 1], c=df["cluster"], cmap="tab10", s=25, alpha=0.8)
    plt.title("Qualification clusters (each dot = one qualification)")
    plt.xlabel("component 1")
    plt.ylabel("component 2")
    plt.tight_layout()
    plt.savefig(OUTPUT_FOLDER / "qualification_clusters.png", dpi=150)
    plt.close()
    say("   saved analysis_output/qualification_clusters.csv and .png")



# 3. Keywords that describe our bursaries

def bursary_keywords():
    say("\n Most important words in bursary descriptions (TF-IDF)")
    df = load_clean("bursaries")
    text = (df["bursary_name"] + " " + df["summary"] + " " + df["fields_of_study"]) if not df.empty else pd.Series(dtype=str)
    text = text[text.str.len() > 20]
    if len(text) < 3:
        return say("   (need at least 3 bursaries with a description)")
    vectorizer = TfidfVectorizer(stop_words="english", max_features=500)
    matrix = vectorizer.fit_transform(text)
    scores = np.asarray(matrix.mean(axis=0)).ravel()           # average score per word
    top = scores.argsort()[::-1][:15]
    terms = vectorizer.get_feature_names_out()
    say("   " + ", ".join(terms[i] for i in top))



# The career recommender 

CAREER_TEXT_COLUMNS = ["career_name", "career_field", "description", "main_responsibilities",
                       "skills_and_abilities", "suggested_school_subjects", "typical_qualifications"]


def build_career_recommender():
    say("\n Career recommender (TF-IDF + cosine similarity, trained on our careers table)")
    df = load_clean("careers")
    if df.empty:
        return None, say("   (no careers data yet)")
    
    df = df[df["record_kind"] == "occupation"].copy()           # ignore general guidance pages
    if df.empty:
        return None, say("   (only general guidance pages found, no real careers yet - "
                         "add the O*NET list or a careers CSV in dataAugmentation first)")
    for column in CAREER_TEXT_COLUMNS:                          # make sure every column exists
        if column not in df.columns:
            df[column] = ""
    df["text"] = df[CAREER_TEXT_COLUMNS].astype(str).agg(" ".join, axis=1)
    df = df[df["description"].str.len() >= 30].reset_index(drop=True)
    if len(df) < 10:
        return None, say(f"   (only {len(df)} careers with descriptions - need at least 10)")

    # "Training" = learning the vocabulary and the word weights from OUR data.
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
    matrix = vectorizer.fit_transform(df["text"])
    say(f"   trained on {len(df)} careers, vocabulary of {len(vectorizer.get_feature_names_out())} terms")

    MODEL_FOLDER.mkdir(exist_ok=True)
    careers = df[["id", "career_name", "career_field", "onet_code", "description"]]
    joblib.dump({"vectorizer": vectorizer, "matrix": matrix, "careers": careers},
                MODEL_FOLDER / "career_recommender.joblib")
    say("   saved models/career_recommender.joblib")

    # Pre-compute "careers similar to this career" so a website can simply READ it from a table
    similarity = cosine_similarity(matrix)
    rows = []
    for i in range(len(df)):
        best = similarity[i].argsort()[::-1][1:6]                 # skip itself (position 0)
        for rank, j in enumerate(best, start=1):
            rows.append({"career_id": int(df.loc[i, "id"]), "similar_career_id": int(df.loc[j, "id"]),
                         "rank": rank, "similarity": round(float(similarity[i, j]), 4)})
    pd.DataFrame(rows).to_csv(OUTPUT_FOLDER / "career_similarity.csv", index=False)
    say("   saved analysis_output/career_similarity.csv")
    return (vectorizer, matrix, careers), None


def recommend(model, text, top_n=5):
   # Match free text to careers.
    vectorizer, matrix, careers = model
    scores = cosine_similarity(vectorizer.transform([text]), matrix).ravel()
    best = scores.argsort()[::-1][:top_n]
    result = careers.iloc[best][["career_name", "career_field"]].copy()
    result["match_score"] = scores[best].round(3)
    return result[result["match_score"] > 0]


def demo_recommender(model):
    # Example sentences written by us. They are NOT collected from users.
    for sentence in ["I like computers, programming and solving logical problems",
                     "I want to help sick people and work in a hospital",
                     "I enjoy building things, bridges and designing structures"]:
        say(f"\n   Interest: '{sentence}'")
        result = recommend(model, sentence)
        say("   " + (result.to_string(index=False).replace("\n", "\n   ") if len(result) else "no match"))



# a supervised classifier 

def riasec_classifier():
    say("\n classifier (supervised learning)")
    df = load_clean("careers")
    if df.empty:
        return say("   (no careers data yet)")
    df = df[(df["riasec_codes"].str.len() > 0) & (df["description"].str.len() >= 30)].copy()
    df["label"] = df["riasec_codes"].str[0]                     # first letter = strongest interest
    counts = df["label"].value_counts()
    if len(df) < 40 or (counts >= 5).sum() < 3:
        return say(f"   skipped: only {len(df)} careers have RIASEC labels. Need ~40+ with "
                   "at least 3 interest types of 5+ careers each.")
    text = df[CAREER_TEXT_COLUMNS].apply(lambda row: " ".join(row.astype(str)), axis=1)
    X = TfidfVectorizer(stop_words="english", sublinear_tf=True).fit_transform(text)
    folds = int(min(5, counts.min()))
    scores = cross_val_score(LogisticRegression(max_iter=1000), X, df["label"], cv=max(2, folds))
    say(f"   cross-validated accuracy: {scores.mean():.0%} (guessing the most common type: "
        f"{counts.max() / len(df):.0%})")
    say("   This model only learns the AI's labels.")


def main():
    go_to_script_folder()
    OUTPUT_FOLDER.mkdir(exist_ok=True)
    say(f"DATA MINING AND MACHINE LEARNING - {TODAY}")
    say("=" * 60)
    mine_subject_pairs()
    cluster_qualifications()
    bursary_keywords()
    model, _ = build_career_recommender() or (None, None)
    if model:
        demo_recommender(model)
    riasec_classifier()
    (OUTPUT_FOLDER / "mining_summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
