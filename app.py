import html
import json
import os

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

# ────────────────────────────────────────────────────
# 페이지 설정
# ────────────────────────────────────────────────────
st.set_page_config(
    page_title="지역화폐 가맹점 지도",
    page_icon="📍",
    layout="wide",
)

st.title("📍 지역화폐 가맹점 지도")
st.caption("화성시 봉담읍 지역화폐 가맹점 현황")

# ────────────────────────────────────────────────────
# 설정
# ────────────────────────────────────────────────────
DATA_FILE = "지역화폐가맹점현황.xls"

SECTOR_COLORS = {
    "일반음식점":        "#E74C3C",
    "기타교육.교습.학원":  "#3498DB",
    "미용실두발전문":     "#9B59B6",
    "입시학원,보습학원":   "#2980B9",
    "편의점":           "#27AE60",
    "커피전문점":        "#795548",
    "피부.체형미관리":    "#E91E63",
    "기타식음료품":      "#FF9800",
    "치킨전문점":        "#F39C12",
    "기타서비스":        "#00BCD4",
}
DEFAULT_COLOR = "#95A5A6"


# ────────────────────────────────────────────────────
# 데이터 로드 (캐싱)
# ────────────────────────────────────────────────────
@st.cache_data
def load_data(filepath: str) -> pd.DataFrame:
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".xls":
        df = pd.read_excel(filepath, engine="xlrd")
    elif ext in (".xlsx", ".xlsm"):
        df = pd.read_excel(filepath, engine="openpyxl")
    else:
        df = pd.read_csv(filepath)

    # 봉담읍 / 화성시 필터
    df = df[
        (df["시군명"] == "화성시") &
        (df["정제도로명주소"].str.contains("봉담읍", na=False))
    ].copy()

    df["정제WGS84위도"] = pd.to_numeric(df["정제WGS84위도"], errors="coerce")
    df["정제WGS84경도"] = pd.to_numeric(df["정제WGS84경도"], errors="coerce")
    df = df.dropna(subset=["정제WGS84위도", "정제WGS84경도"]).reset_index(drop=True)

    # 업종 정제
    df["업종_정제"] = (
        df["업종명"]
        .fillna("")
        .str.replace(r"[()]", "", regex=True)
        .str.split("/")
        .str[0]
        .str.strip()
    )
    return df


def get_color(sector: str) -> str:
    return SECTOR_COLORS.get(sector, DEFAULT_COLOR)


# ────────────────────────────────────────────────────
# 사이드바 필터
# ────────────────────────────────────────────────────
with st.sidebar:
    st.header("🔍 필터")

    # 파일 업로드 (선택)
    # uploaded = st.file_uploader(
    #     "엑셀 파일 교체 (선택)",
    #     type=["xls", "xlsx"],
    #     help="파일을 올리지 않으면 기본 데이터를 사용합니다.",
    # )
    # filepath = uploaded if uploaded is not None else DATA_FILE
    filepath = DATA_FILE
    
    try:
        df = load_data(filepath)
    except Exception as e:
        st.error(f"파일 로드 실패: {e}")
        st.stop()

    # 업종 드롭다운
    top_sectors = list(SECTOR_COLORS.keys())
    other_sectors = sorted([
        s for s in df["업종_정제"].unique()
        if s not in top_sectors and s
    ])
    all_sectors = ["전체 업종"] + top_sectors + other_sectors

    selected_sector = st.selectbox("업종 선택", all_sectors)

    # 상호명 검색
    search_query = st.text_input("상호명 검색", placeholder="예: 카페, 학원...")

    # 표시 개수 제한
    # max_pins = st.slider(
    #     "최대 표시 핀 수",
    #     min_value=100,
    #     max_value=len(df),
    #     value=min(1000, len(df)),
    #     step=100,
    # )
    max_pins = len(df)

    st.divider()

    # 범례
    st.subheader("🎨 업종 색상")
    for sector, color in SECTOR_COLORS.items():
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:8px;margin:3px 0;">'
            f'<div style="width:12px;height:12px;border-radius:50%;'
            f'background:{color};flex-shrink:0;"></div>'
            f'<span style="font-size:13px;">{sector}</span></div>',
            unsafe_allow_html=True,
        )
    st.markdown(
        f'<div style="display:flex;align-items:center;gap:8px;margin:3px 0;">'
        f'<div style="width:12px;height:12px;border-radius:50%;'
        f'background:{DEFAULT_COLOR};flex-shrink:0;"></div>'
        f'<span style="font-size:13px;">기타 업종</span></div>',
        unsafe_allow_html=True,
    )


# ────────────────────────────────────────────────────
# 데이터 필터링
# ────────────────────────────────────────────────────
filtered = df.copy()

if selected_sector != "전체 업종":
    filtered = filtered[filtered["업종_정제"] == selected_sector]

if search_query.strip():
    filtered = filtered[
        filtered["상호명"].str.contains(search_query.strip(), case=False, na=False)
    ]

filtered = filtered.head(max_pins)

# 상단 지표
col1, col2, col3 = st.columns(3)
col1.metric("전체 가맹점", f"{len(df):,}개")
col2.metric("필터 결과", f"{len(filtered):,}개")
# col3.metric("업종", f"{filtered['업종_정제'].nunique()}개")
col3.metric("업종", f"{filtered}")


# ────────────────────────────────────────────────────
# 지도 생성
# ────────────────────────────────────────────────────
@st.cache_data
def build_map(data_json: str, color_map_json: str, default_color: str) -> folium.Map:
    data = json.loads(data_json)
    color_map = json.loads(color_map_json)

    if not data:
        m = folium.Map(location=[37.2159, 126.9554], zoom_start=13, tiles="CartoDB positron")
        return m

    lats = [r[0] for r in data]
    lons = [r[1] for r in data]
    m = folium.Map(
        location=[sum(lats)/len(lats), sum(lons)/len(lons)],
        zoom_start=13,
        tiles="CartoDB positron",
    )

    from folium.plugins import FastMarkerCluster

    callback = """
    function(row) {{
        var colorMap = {color_map};
        var defaultColor = '{default_color}';
        var name = row[2], addr = row[3], sector = row[4];
        var color = colorMap[sector] || defaultColor;
        var icon = L.divIcon({{
            html: '<div style="width:12px;height:12px;border-radius:50%;background:' + color +
                  ';border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4);"></div>',
            className: '', iconSize:[12,12], iconAnchor:[6,6]
        }});
        var mk = L.marker([row[0], row[1]], {{icon: icon}});
        mk.bindPopup(
            '<div style="font-family:sans-serif;font-size:13px;min-width:180px;line-height:1.6;">' +
            '<b style="font-size:14px;">' + name + '</b><br>' +
            '<span style="color:#555;">' + addr + '</span><br>' +
            '<span style="display:inline-block;margin-top:4px;padding:2px 8px;border-radius:4px;' +
            'font-size:11px;color:#fff;background:' + color + ';">' + sector + '</span>' +
            '</div>', {{maxWidth:260}}
        );
        mk.bindTooltip(name, {{direction:'top', offset:[0,-6]}});
        return mk;
    }}
    """.format(color_map=color_map_json, default_color=default_color)

    FastMarkerCluster(
        data=data,
        callback=callback,
        options={
            "maxClusterRadius": 50,
            "disableClusteringAtZoom": 16,
            "spiderfyOnMaxZoom": True,
            "chunkedLoading": True,
        },
    ).add_to(m)

    return m


# 캐시 키용 JSON 직렬화
data_for_map = [
    [
        float(row["정제WGS84위도"]),
        float(row["정제WGS84경도"]),
        html.escape(str(row["상호명"])        if pd.notna(row["상호명"])        else "이름 없음"),
        html.escape(str(row["정제도로명주소"]) if pd.notna(row["정제도로명주소"]) else ""),
        html.escape(str(row["업종_정제"])),
    ]
    for _, row in filtered.iterrows()
]

m = build_map(
    json.dumps(data_for_map,              ensure_ascii=False),
    json.dumps(SECTOR_COLORS,             ensure_ascii=False),
    DEFAULT_COLOR,
)

# 지도 렌더링
st_folium(m, use_container_width=True, height=600, returned_objects=[])

# 하단 데이터 테이블 (토글)
with st.expander(f"📋 데이터 테이블 ({len(filtered):,}개)"):
    st.dataframe(
        filtered[["상호명", "업종_정제", "정제도로명주소", "정제WGS84위도", "정제WGS84경도"]].rename(
            columns={
                "업종_정제": "업종",
                "정제도로명주소": "주소",
                "정제WGS84위도": "위도",
                "정제WGS84경도": "경도",
            }
        ),
        use_container_width=True,
        height=300,
    )
