import streamlit as st
import pickle
import pandas as pd
import requests

# =====================================================================
# PAGE SETUP
# =====================================================================
st.set_page_config(page_title="Movie Recommender", page_icon="🎬", layout="wide")

# Custom look for the movie cards and the genre pill bar.
st.markdown("""
<style>
.movie-card {
    background-color: #1e1e1e;
    border-radius: 10px;
    padding: 10px;
    margin-bottom: 12px;
}
.movie-title {
    font-weight: 600;
    font-size: 0.9rem;
    margin-top: 6px;
    text-align: center;
}
.genre-scroll {
    display: flex;
    overflow-x: auto;      
    white-space: nowrap;
    gap: 8px;
    padding: 4px 4px 12px 4px;
}
.genre-pill {
    display: inline-block;
    padding: 6px 16px;
    border-radius: 20px;
    background-color: #262730;
    color: #fafafa !important;
    text-decoration: none !important;
    font-size: 0.85rem;
    border: 1px solid #3a3b45;
    flex-shrink: 0;         
}
.genre-pill.active {
    background-color: #ff4b4b;
    border-color: #ff4b4b;
    font-weight: 600;
}
</style>
""", unsafe_allow_html=True)

# =====================================================================
# CONFIG / CONSTANTS
# =====================================================================
API_KEY = st.secrets["TMDB_API_KEY"]

GENRE_LIST = [
    "Any", "Action", "Adventure", "Animation", "Comedy", "Crime",
    "Documentary", "Drama", "Family", "Fantasy", "History", "Horror",
    "Music", "Mystery", "Romance", "Science Fiction", "TV Movie",
    "Thriller", "War", "Western"
]

GENRE_NAME_TO_ID = {
    "Action": 28, "Adventure": 12, "Animation": 16, "Comedy": 35, "Crime": 80,
    "Documentary": 99, "Drama": 18, "Family": 10751, "Fantasy": 14, "History": 36,
    "Horror": 27, "Music": 10402, "Mystery": 9648, "Romance": 10749,
    "Science Fiction": 878, "TV Movie": 10770, "Thriller": 53, "War": 10752, "Western": 37
}

PLACEHOLDER_IMAGE = "https://via.placeholder.com/500x750?text=No+Image"

# =====================================================================
# LOAD YOUR TRAINED DATA
# =====================================================================
movies_dict = pickle.load(open("movies_dict.pkl", "rb"))
similarity = pickle.load(open('similarity_matrix.pkl', 'rb'))
movies = pd.DataFrame(movies_dict)

# =====================================================================
# SIDEBAR: GLOBAL FILTERS
# =====================================================================
st.sidebar.header("⚙️ Search Filters")
min_rating = st.sidebar.slider("Minimum Rating ⭐", min_value=0.0, max_value=10.0, value=0.0, step=0.5)
movie_count = st.sidebar.slider(
    "Number of movies to recommend 🎬",
    min_value=5,
    max_value=30,
    value=10,
    step=5
)

# =====================================================================
# DATA FETCHING
# =====================================================================

@st.cache_data(show_spinner=False)
def fetch_movie_info(movie_id, title):
    url = f"https://api.themoviedb.org/3/movie/{movie_id}?api_key={API_KEY}"

    try:

        response = requests.get(url, timeout=25)
        print("TMDB STATUS:", response.status_code)
        print("TMDB RESPONSE:", response.text[:500])
        response.raise_for_status()
        data = response.json()

        if data.get("poster_path"):
            poster_url = "https://image.tmdb.org/t/p/w500" + data["poster_path"]
        else:
            poster_url = PLACEHOLDER_IMAGE

        genre_names = []
        for genre in data.get("genres", []):
            genre_names.append(genre["name"])

        movie = {
            "movie_id": movie_id,
            "title": title,
            "poster": poster_url,
            "overview": data.get("overview") or "No description available.",
            "release_date": data.get("release_date") or "Unknown",
            "rating": data.get("vote_average", 0),
            "genres": genre_names,
        }
        return movie

    except requests.exceptions.RequestException as error:
        print(f"Failed to fetch info for movie {movie_id}: {error}")
        return {
            "movie_id": movie_id,
            "title": title,
            "poster": PLACEHOLDER_IMAGE,
            "overview": "Details unavailable right now.",
            "release_date": "Unknown",
            "rating": 0,
            "genres": [],
        }


@st.cache_data(show_spinner=False)
def fetch_trailer_url(movie_id):
    url = f"https://api.themoviedb.org/3/movie/{movie_id}/videos?api_key={API_KEY}"

    try:
        response = requests.get(url, timeout=25)
        response.raise_for_status()
        videos = response.json().get("results", [])

        for video in videos:
            if video.get("type") == "Trailer" and video.get("site") == "YouTube":
                return f"https://www.youtube.com/watch?v={video['key']}"

    except requests.exceptions.RequestException as error:
        print(f"Failed to fetch trailer for movie {movie_id}: {error}")

    return None



@st.cache_data(show_spinner=False, ttl=300)
def fetch_top_recommended_movies(min_rating=0.0, count=10):
    url = f"https://api.themoviedb.org/3/movie/popular?api_key={API_KEY}"

    try:
        movie_list = []
        page = 1

        while len(movie_list) < count and page <= 2:
            response = requests.get(
                url + f"&page={page}",
                timeout=25
            )
            response.raise_for_status()

            raw_movies = response.json().get("results", [])

            for raw_movie in raw_movies:
                rating = raw_movie.get("vote_average", 0)

                if rating < min_rating:
                    continue

                poster_path = raw_movie.get("poster_path")

                poster_url = (
                    "https://image.tmdb.org/t/p/w500" + poster_path
                    if poster_path
                    else PLACEHOLDER_IMAGE
                )

                movie_list.append({
                    "movie_id": raw_movie["id"],
                    "title": raw_movie["title"],
                    "poster": poster_url,
                    "overview": raw_movie.get("overview") or "No description available.",
                    "release_date": raw_movie.get("release_date") or "Unknown",
                    "rating": rating,
                    "genres": []
                })

                if len(movie_list) == count:
                    break

            page += 1

        return movie_list

    except requests.exceptions.RequestException as error:
        print(f"Failed to fetch top movies: {error}")
        return []



# =====================================================================
# RECOMMENDATION LOGIC
# =====================================================================

def get_similar_movies(selected_title, genre_filter="Any", min_rating=0.0, count=10):
    selected_index = movies[movies["title"] == selected_title].index[0]
    similarity_scores = similarity[selected_index]

    scored_movies = list(enumerate(similarity_scores))
    scored_movies.sort(key=lambda pair: pair[1], reverse=True)

    candidates = scored_movies[1:61]

    matching_movies = []

    for index, _score in candidates:
        movie_id = movies.iloc[index].movie_id
        title = movies.iloc[index].title

        if not movie_id:
            continue

        movie = fetch_movie_info(movie_id, title)

        if genre_filter != "Any" and genre_filter not in movie["genres"]:
            continue

        if movie["rating"] < min_rating:
            continue

        matching_movies.append(movie)

        if len(matching_movies) == count:
            break

    return matching_movies


# =====================================================================
# UI: GENRE PILL BAR
# =====================================================================
selected_genre = st.query_params.get("genre", "Any")
if selected_genre not in GENRE_LIST:
    selected_genre = "Any"

pill_bar_html = '<div class="genre-scroll">'
for genre in GENRE_LIST:
    css_class = "genre-pill active" if genre == selected_genre else "genre-pill"
    pill_bar_html += f'<a href="?genre={genre}" target="_self" class="{css_class}">{genre}</a>'
pill_bar_html += "</div>"

st.markdown(pill_bar_html, unsafe_allow_html=True)
st.divider()

# =====================================================================
# UI: TITLE
# =====================================================================
st.title("🎬 Movie Recommender System")
if min_rating > 0:
    st.caption(f"Filtering by genre: **{selected_genre}** | Minimum Rating: **{min_rating}⭐+**")
else:
    st.caption(f"Filtering by genre: **{selected_genre}**")


# =====================================================================
# UI: SHARED CARD GRID
# =====================================================================
def show_movie_grid(movie_list):
    for row_start in range(0, len(movie_list), 5):
        row_of_movies = movie_list[row_start:row_start + 5]
        columns = st.columns(5)

        for column, movie in zip(columns, row_of_movies):
            with column:
                st.markdown('<div class="movie-card">', unsafe_allow_html=True)
                st.image(movie["poster"], width="stretch")
                st.markdown(f'<div class="movie-title">{movie["title"]}</div>', unsafe_allow_html=True)

                with st.expander("Details"):
                    st.write(f"**Release date:** {movie['release_date']}")
                    st.write(f"**Rating:** ⭐ {movie['rating']:.1f}/10")
                    if movie["genres"]:
                        st.write(f"**Genres:** {', '.join(movie['genres'])}")
                    st.write(movie["overview"])

                    trailer_url = fetch_trailer_url(movie["movie_id"])
                    if trailer_url:
                        st.video(trailer_url)
                    else:
                        st.caption("No trailer available.")

                st.markdown("</div>", unsafe_allow_html=True)

# =====================================================================
# UI: TOP RECOMMENDED MOVIES
# =====================================================================

st.subheader("🔥 Top Recommended Movies")

with st.spinner("Loading top recommended movies..."):
    top_movies = fetch_top_recommended_movies(
        min_rating=min_rating,
        count=movie_count
    )

if top_movies:
    show_movie_grid(top_movies)
else:
    st.warning("No popular movies found. Try lowering the minimum rating.")

st.divider()


# =====================================================================
# UI: GENRE BROWSING
# =====================================================================

if selected_genre != "Any":
    st.subheader(f"Top {selected_genre} Movies")

    with st.spinner(f"Loading {selected_genre} movies..."):
        genre_movies = fetch_popular_movies_by_genre(
            selected_genre,
            min_rating=min_rating
        )

    if genre_movies:
        show_movie_grid(genre_movies)
    else:
        st.warning(
            f"No {selected_genre} movies found matching "
            f"your minimum rating of {min_rating}⭐."
        )

    st.divider()
    st.subheader("Or get recommendations based on a movie you like")


# =====================================================================
# UI: MOVIE-BASED RECOMMENDATIONS
# =====================================================================

selected_movie = st.selectbox("What do you like?", movies["title"].values)

with st.spinner("Finding movies for you..."):
    recommended_movies = get_similar_movies(
        selected_movie,
        genre_filter=selected_genre,
        min_rating=min_rating
    )

if not recommended_movies:
    st.warning(
        "No recommendations matched your filters. "
        "Try lowering the rating requirement or changing the genre."
    )
else:
    if selected_genre != "Any" or min_rating > 0:
        if len(recommended_movies) < 10:
            st.info(
                f"Only {len(recommended_movies)} recommendation(s) "
                "met all your filter criteria."
            )

    show_movie_grid(recommended_movies)
