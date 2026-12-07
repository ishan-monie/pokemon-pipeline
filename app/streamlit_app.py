"""Pokemon competitive team builder.

Pick up to 6 Pokemon and see how the team holds up: type weaknesses, where it is exposed,
which Pokemon would patch the holes, and how it compares with each competitive tier.

Reads the dbt mart tables in Snowflake (DBT_DB.POKEMON). Run from this folder with
SNOWFLAKE_USER and SNOWFLAKE_PRIVATE_KEY_PATH set in your own terminal:
    streamlit run streamlit_app.py
"""
import math
import os

import altair as alt
import pandas as pd
import snowflake.connector
import streamlit as st
from cryptography.hazmat.primitives import serialization

st.set_page_config(page_title="Pokemon Team Builder", page_icon="⚡", layout="wide",
                   initial_sidebar_state="collapsed")

# ---------- design tokens ----------
SURFACE, GRID, INK, INK_2 = "#191919", "#2e2e2e", "#efefef", "#9c9c9c"
BLUE, ORANGE, RED = "#338ced", "#e76624", "#eb6263"
# diverging damage scale: blues resist, grey neutral, reds weak
MULT_DOMAIN = [0, 0.25, 0.5, 1, 2, 4]
MULT_RANGE = ["#1757ac", "#2370cd", "#519ced", "#3a3a3a", "#e26a6b", "#b3262a"]
TIER_ORDER = ["AG", "Uber", "OU", "UUBL", "UU", "RUBL", "RU", "NUBL", "NU", "PUBL", "PU", "ZUBL", "ZU"]
STAT_COLS = ["hp", "attack", "defense", "special_attack", "special_defense", "speed"]
POKE_TYPE = {
    "normal": "#A8A77A", "fire": "#EE8130", "water": "#6390F0", "electric": "#F7D02C", "grass": "#7AC74C",
    "ice": "#96D9D6", "fighting": "#C22E28", "poison": "#A33EA1", "ground": "#E2BF65", "flying": "#A98FF3",
    "psychic": "#F95587", "bug": "#A6B91A", "rock": "#B6A136", "ghost": "#735797", "dragon": "#6F35FC",
    "dark": "#705746", "steel": "#B7B7CE", "fairy": "#D685AD",
}
SPRITE = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/{}.png"

st.markdown(
    f"""
    <style>
      .block-container {{ padding-top: 1.4rem; padding-bottom: 2rem; max-width: 1500px; }}
      h1 {{ font-size: 2.1rem !important; margin-bottom: 0 !important; }}
      .sub {{ color: {INK_2}; font-size: 1.02rem; margin: .15rem 0 1.0rem 0; }}
      .sub b {{ color: {INK}; }}
      div[data-testid="stMetric"] {{ background: {SURFACE}; border: 1px solid {GRID};
          border-radius: 12px; padding: .8rem 1.1rem; }}
      div[data-testid="stMetricValue"] {{ font-size: 1.8rem; }}
      div[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: 12px; border-color: {GRID};
          background: {SURFACE}; }}
      .ctitle {{ font-weight: 600; font-size: 1.02rem; margin-bottom: .05rem; }}
      .cnote {{ color: {INK_2}; font-size: .82rem; margin-bottom: .4rem; }}
      .mon {{ text-align: center; }}
      .mon .nm {{ font-weight: 600; font-size: 1rem; margin-top: -.3rem; }}
      .mon .meta {{ color: {INK_2}; font-size: .8rem; }}
      .hero {{ border-radius: 16px; padding: 1.5rem 1.8rem; margin-bottom: 1.1rem;
          background: radial-gradient(1200px 300px at 0% 0%, #1d3557 0%, rgba(25,25,25,0) 60%),
                      linear-gradient(120deg, #1b2a41 0%, #191919 70%); border: 1px solid {GRID}; }}
      .hero h1 {{ font-size: 2.3rem !important; margin: 0 !important; letter-spacing: -0.5px; }}
      .hero p {{ color: {INK_2}; margin: .3rem 0 0 0; font-size: 1.02rem; }}
      .sec {{ text-transform: uppercase; letter-spacing: .12em; font-size: .74rem; color: {INK_2};
          margin: 1.4rem 0 .5rem 0; display: flex; align-items: center; gap: .7rem; }}
      .sec::after {{ content: ""; flex: 1; height: 1px; background: {GRID}; }}
      .mon {{ border: 1px solid {GRID}; border-radius: 14px; padding: .7rem .4rem .8rem .4rem; }}
      .badge {{ display: inline-block; padding: 1px 10px; border-radius: 999px; font-size: .72rem;
          font-weight: 600; color: #111; margin: 0 2px; text-transform: capitalize; }}
      div[data-testid="stMetric"] {{ border-left: 3px solid {BLUE}; }}
      .chip {{ display: inline-block; padding: 1px 9px; border-radius: 999px; font-size: .74rem;
          border: 1px solid {GRID}; color: {INK}; margin-top: 3px; }}
    </style>
    """,
    unsafe_allow_html=True,
)

alt.themes.register("pokemon", lambda: {"config": {
    "background": SURFACE, "view": {"stroke": None},
    "axis": {"labelColor": INK_2, "titleColor": INK_2, "gridColor": GRID, "domainColor": GRID,
             "tickColor": GRID, "labelFontSize": 12, "titleFontSize": 12, "titleFontWeight": "normal"},
    "legend": {"labelColor": INK, "titleColor": INK_2, "labelFontSize": 12, "orient": "bottom"}}})
alt.themes.enable("pokemon")


def section(label: str):
    st.markdown(f'<div class="sec">{label}</div>', unsafe_allow_html=True)


# ---------- data access ----------
@st.cache_resource
def get_connection():
    """Key-pair login, same credentials dbt uses."""
    with open(os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"], "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    key_bytes = key.private_bytes(encoding=serialization.Encoding.DER,
                                  format=serialization.PrivateFormat.PKCS8,
                                  encryption_algorithm=serialization.NoEncryption())
    return snowflake.connector.connect(
        account="AD91361.us-east-2.aws", user=os.environ["SNOWFLAKE_USER"], private_key=key_bytes,
        role="ACCOUNTADMIN", warehouse="DEMO_WH", database="DBT_DB", schema="POKEMON")


@st.cache_data(ttl=3600)
def query(sql: str) -> pd.DataFrame:
    df = get_connection().cursor().execute(sql).fetch_pandas_all()
    df.columns = [c.lower() for c in df.columns]
    return df


mons = query("""
    select d.pokemon_id, d.pokemon_name, d.generation_id, d.type_combo, d.competitive_tier, d.tier_rank,
           d.is_final_stage, d.is_legendary_or_mythical,
           f.hp, f.attack, f.defense, f.special_attack, f.special_defense, f.speed, f.total_stats
    from dim_pokemon d join fct_pokemon_stats f using (pokemon_id)
""")
matchups = query("select pokemon_id, attacking_type, multiplier from fct_pokemon_matchups")
relations = query("select attacking_type, defending_type, multiplier from stg_type_relations")
REL = {(a, d): m for a, d, m in relations.itertuples(index=False)}  # missing pair = 1x
all_types = sorted(matchups["attacking_type"].unique())
by_name = mons.set_index("pokemon_name")
pretty = lambda s: s.replace("-", " ").title()

# ---------- header ----------
st.markdown(
    '<div class="hero"><h1>⚡ Pokémon team builder</h1>'
    '<p>Build a team of six, find the types that break it, and see who patches the holes. '
    'Built on PokeAPI stats and Smogon competitive tiers.</p></div>', unsafe_allow_html=True)
DEFAULT = ["garchomp", "gholdengo", "kingambit", "dragapult", "great-tusk", "corviknight"]
default_team = [n for n in DEFAULT if n in by_name.index]

# ---------- one row of controls ----------
s1, s2 = st.columns([3.4, 1.8])
team_names = s1.multiselect("Your team (up to 6)", sorted(mons["pokemon_name"]), default=default_team,
                            max_selections=6, format_func=pretty,
                            help="Type to search all 1,025 Pokémon.")
pool_tiers = s2.multiselect("Suggest Pokémon from tiers", [t for t in TIER_ORDER], default=["OU", "UUBL", "UU"],
                            help="Smogon singles tiers from Pokemon Showdown. OU is the most-played tier.")
if not team_names:
    st.info("Pick at least one Pokémon to start.")
    st.stop()

team = by_name.loc[team_names].reset_index()
team["label"] = team["pokemon_name"].map(pretty)

# ---------- team cards ----------
section("Your team")
cols = st.columns(6)
for c, (_, r) in zip(cols, team.iterrows()):
    types = r.type_combo.split("/")
    c1c = POKE_TYPE.get(types[0], BLUE)
    c2c = POKE_TYPE.get(types[-1], c1c)
    badges = "".join(f'<span class="badge" style="background:{POKE_TYPE.get(t, INK_2)}">{t}</span>' for t in types)
    with c:
        st.markdown(
            f'<div class="mon" style="background:linear-gradient(160deg,{c1c}33 0%,{SURFACE} 55%,{c2c}22 100%);'
            f'border-top:3px solid {c1c}">'
            f'<img src="{SPRITE.format(r.pokemon_id)}" width="110">'
            f'<div class="nm">{r.label}</div><div style="margin:.25rem 0">{badges}</div>'
            f'<span class="chip">{r.competitive_tier}</span> <span class="chip">{int(r.total_stats)} total</span></div>',
            unsafe_allow_html=True)

# ---------- team matchup maths ----------
tm = matchups[matchups["pokemon_id"].isin(team["pokemon_id"])].merge(
    team[["pokemon_id", "label"]], on="pokemon_id")
exposure = (tm.groupby("attacking_type")
              .agg(weak=("multiplier", lambda m: int((m > 1).sum())),
                   resist=("multiplier", lambda m: int((m < 1).sum())))
              .reset_index())
exposure["net"] = exposure["weak"] - exposure["resist"]
worst = exposure.sort_values(["net", "weak"], ascending=False).iloc[0]
n_holes = int((exposure["net"] >= 2).sum())

st.markdown(
    f'<div class="sub">Biggest hole: <b>{worst.attacking_type.title()}</b> hits '
    f'<b>{int(worst.weak)} of {len(team)}</b> of your Pokémon super effectively and only '
    f'{int(worst.resist)} resist it. <b>{n_holes}</b> type{"s" if n_holes != 1 else ""} '
    f'{"are" if n_holes != 1 else "is"} a serious weakness for the team.</div>', unsafe_allow_html=True)

section("Team snapshot")
k1, k2, k3, k4 = st.columns(4)
k1.metric("Average total stats", f"{team['total_stats'].mean():.0f}")
k2.metric("Average speed", f"{team['speed'].mean():.0f}")
k3.metric("Types the team is weak to", int((exposure["weak"] > 0).sum()), f"{n_holes} serious", delta_color="off")
k4.metric("Types the team resists or is immune to", int((exposure["resist"] > 0).sum()))
st.write("")


def card_header(title: str, note: str):
    st.markdown(f'<div class="ctitle">{title}</div><div class="cnote">{note}</div>', unsafe_allow_html=True)


# ---------- row: weakness grid + exposure ----------
section("Defense")
c1, c2 = st.columns([1.5, 1])
with c1, st.container(border=True):
    card_header("Weakness grid", "Damage each attacking type does to each team member. Red hurts, blue resists.")
    order = list(team["label"])
    grid = tm.assign(text=tm["multiplier"].map({4.0: "4×", 2.0: "2×", 0.5: "½×", 0.25: "¼×", 0.0: "0"}).fillna(""))
    base = alt.Chart(grid).encode(
        x=alt.X("label:N", title=None, sort=order, axis=alt.Axis(labelAngle=0, orient="top")),
        y=alt.Y("attacking_type:N", title=None, sort=alt.SortField("attacking_type")))
    rect = base.mark_rect(stroke=SURFACE, strokeWidth=2, cornerRadius=4).encode(
        color=alt.Color("multiplier:O", legend=None, scale=alt.Scale(domain=MULT_DOMAIN, range=MULT_RANGE)),
        tooltip=[alt.Tooltip("label:N", title="Pokémon"), alt.Tooltip("attacking_type:N", title="Attacker"),
                 alt.Tooltip("multiplier:Q", title="Damage taken", format=".2g")])
    txt = base.mark_text(color=INK, fontSize=12, fontWeight="bold").encode(text="text:N")
    st.altair_chart((rect + txt).properties(height=500), use_container_width=True, theme=None)

with c2, st.container(border=True):
    card_header("Where the team is exposed", "Members weak to each type minus members that resist it.")
    exp = exposure.assign(side=exposure["net"].map(lambda v: "Exposed" if v > 0 else ("Covered" if v < 0 else "Even")))
    st.altair_chart(
        alt.Chart(exp).mark_bar(cornerRadius=3, size=14).encode(
            x=alt.X("net:Q", title="Weak − resist", axis=alt.Axis(tickMinStep=1)),
            y=alt.Y("attacking_type:N", title=None, sort=alt.SortField("net", order="descending")),
            color=alt.Color("side:N", title=None,
                            scale=alt.Scale(domain=["Exposed", "Even", "Covered"], range=[RED, INK_2, BLUE])),
            tooltip=[alt.Tooltip("attacking_type:N", title="Attacker"), alt.Tooltip("weak:Q", title="Weak"),
                     alt.Tooltip("resist:Q", title="Resist / immune")],
        ).properties(height=500), use_container_width=True, theme=None)


# ---------- threat check ----------
section("Matchups")
with st.container(border=True):
    card_header("Threat check",
                "Pick an opponent's type(s). Takes = the worst hit from those types; "
                "Deals = your Pokémon's best STAB hit back.")
    tcol1, tcol2 = st.columns([1.5, 1])
    with tcol1:
        opp_types = st.multiselect("Opponent's types (1–2)", all_types, default=["fire", "flying"],
                                   max_selections=2, format_func=str.title)

    def rel_mult(att, defenders):
        out = 1.0
        for d in defenders:
            out *= REL.get((att, d), 1.0)
        return out

    if not opp_types:
        with tcol1:
            st.info("Choose one or two opponent types.")
    else:
        taken = tm[tm["attacking_type"].isin(opp_types)].groupby("pokemon_id")["multiplier"].max()
        rows = []
        for _, r in team.iterrows():
            takes = float(taken.get(r.pokemon_id, 1.0))
            deals = max(rel_mult(t, opp_types) for t in r.type_combo.split("/"))
            # score: hit hard, take little (immunity counts as 1/8 so the log is defined)
            score = math.log2(deals or 0.125) - math.log2(takes or 0.125)
            rows.append({"label": r.label, "takes": takes, "deals": deals, "score": score,
                         "total_stats": r.total_stats})
        res = pd.DataFrame(rows)
        best = res.sort_values(["score", "total_stats"], ascending=False).iloc[0]
        safe = res[res["takes"] <= 1]
        with tcol2:
            if best["takes"] > 1:
                st.markdown(f'<div class="sub"><b>No safe answer.</b> Every member takes super effective damage '
                            f'from this opponent. Best option is <b>{best.label}</b>.</div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="sub">Best answer: <b>{best.label}</b>. It takes '
                            f'<b>{best.takes:g}×</b> and hits back for <b>{best.deals:g}×</b>. '
                            f'{len(safe)} of {len(res)} members take neutral or resisted damage.</div>',
                            unsafe_allow_html=True)
            st.caption("The best answer is the member with the biggest gap between damage dealt and damage taken.")
        long = pd.concat([res[["label", "takes"]].rename(columns={"takes": "mult"}).assign(side="Takes"),
                          res[["label", "deals"]].rename(columns={"deals": "mult"}).assign(side="Deals")])
        long["mult"] = long["mult"].round(3)
        long["text"] = long["mult"].map({4.0: "4×", 2.0: "2×", 1.0: "1×", 0.5: "½×", 0.25: "¼×", 0.0: "0"})
        b = alt.Chart(long).encode(
            x=alt.X("side:N", title=None, sort=["Takes", "Deals"], axis=alt.Axis(labelAngle=0, orient="top")),
            y=alt.Y("label:N", title=None, sort=list(team["label"])))
        # "Takes" is bad when high (red); "Deals" is good when high, so its colour scale is flipped
        takes_layer = b.transform_filter(alt.datum.side == "Takes").mark_rect(
            stroke=SURFACE, strokeWidth=2, cornerRadius=4).encode(
            color=alt.Color("mult:O", legend=None, scale=alt.Scale(domain=MULT_DOMAIN, range=MULT_RANGE)),
            tooltip=["label", "side", alt.Tooltip("mult:Q", title="Multiplier")])
        deals_layer = b.transform_filter(alt.datum.side == "Deals").mark_rect(
            stroke=SURFACE, strokeWidth=2, cornerRadius=4).encode(
            color=alt.Color("mult:O", legend=None,
                            scale=alt.Scale(domain=MULT_DOMAIN, range=list(reversed(MULT_RANGE)))),
            tooltip=["label", "side", alt.Tooltip("mult:Q", title="Multiplier")])
        txt = b.mark_text(color=INK, fontSize=13, fontWeight="bold").encode(text="text:N")
        with tcol1:
            st.altair_chart((takes_layer + deals_layer + txt).properties(height=34 * len(res) + 40),
                            use_container_width=True, theme=None)

# ---------- row: suggestions + stat ladder ----------
section("Build and compare")
c3, c4 = st.columns([1, 1.1])
with c3, st.container(border=True):
    card_header("Who would patch the holes", "Pokémon from your chosen tiers that resist the types hurting you most.")
    holes = exposure.set_index("attacking_type")["net"].clip(lower=0)
    pool = mons[mons["competitive_tier"].isin(pool_tiers) & ~mons["pokemon_id"].isin(team["pokemon_id"])]
    if pool.empty or holes.sum() == 0:
        st.info("Nothing to patch, or no Pokémon in the selected tiers." if holes.sum() == 0 else
                "No Pokémon in the selected tiers.")
    else:
        mat = matchups[matchups["pokemon_id"].isin(pool["pokemon_id"])].pivot(
            index="pokemon_id", columns="attacking_type", values="multiplier")
        credit = mat.apply(lambda col: col.map(lambda m: 1.5 if m == 0 else (1 if m < 1 else (-1 if m > 1 else 0))))
        score = (credit * holes.reindex(credit.columns).fillna(0)).sum(axis=1).rename("score")
        top = (pool.merge(score, left_on="pokemon_id", right_index=True)
                   .sort_values(["score", "total_stats"], ascending=False).head(8))
        top["label"] = top["pokemon_name"].map(pretty)
        st.altair_chart(
            alt.Chart(top).mark_bar(cornerRadius=3, size=18, color=BLUE).encode(
                x=alt.X("score:Q", title="Coverage score (higher patches more)"),
                y=alt.Y("label:N", title=None, sort=alt.SortField("score", order="descending")),
                tooltip=[alt.Tooltip("label:N", title="Pokémon"), "type_combo", "competitive_tier",
                         alt.Tooltip("total_stats:Q", title="Total stats"), alt.Tooltip("score:Q", format=".1f")],
            ).properties(height=330), use_container_width=True, theme=None)
        st.caption("Score adds credit for each of your weak types the Pokémon resists, "
                   "and subtracts it for types it is also weak to. Ties go to higher total stats.")

with c4, st.container(border=True):
    card_header("Stat ladder by competitive tier",
                "Total stats of every Pokémon in each tier; your team is marked in orange.")
    ranked = mons[mons["tier_rank"].notna()]
    present = [t for t in TIER_ORDER if t in set(ranked["competitive_tier"])]
    box = alt.Chart(ranked).mark_boxplot(extent="min-max", color=BLUE, opacity=0.55, size=22,
                                         median=dict(color=INK)).encode(
        x=alt.X("competitive_tier:N", title="Tier (strongest → weakest)", sort=present, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("total_stats:Q", title="Total stats", scale=alt.Scale(zero=False)))
    pts = alt.Chart(team).mark_point(shape="diamond", size=170, filled=True, color=ORANGE,
                                     stroke=SURFACE, strokeWidth=1.5).encode(
        x=alt.X("competitive_tier:N", sort=present),
        y="total_stats:Q",
        tooltip=[alt.Tooltip("label:N", title="Pokémon"), "competitive_tier",
                 alt.Tooltip("total_stats:Q", title="Total stats")])
    st.altair_chart((box + pts).properties(height=330), use_container_width=True, theme=None)
    st.caption("Higher tiers are not simply higher stats: usage depends on typing, abilities and moves too.")

st.caption("Data: PokeAPI (stats, types, evolutions) and Pokémon Showdown (Smogon tiers), loaded by a Fivetran "
           "Connector SDK connector and modeled with dbt in Snowflake. Tiers are a snapshot of Gen 9 singles.")
