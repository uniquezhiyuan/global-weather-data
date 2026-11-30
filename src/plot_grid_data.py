import os
from datetime import datetime
import requests
import matplotlib.pyplot as plt
import numpy as np
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import geopandas as gpd
from shapely.geometry import box

# ==========================================
# 1. 集中配置查询与绘图参数（修改此处即可一键切换范围、时间和要素）
# ==========================================
LON_RANGE = (-180.0, 180.0)          # 经度范围 (lon_min, lon_max)
LAT_RANGE = (-90.0, 90.0)            # 纬度范围 (lat_min, lat_max)
VARIABLE = "ssrd"                    # 气象变量名 (如 't2m', 'ssrd', 'tp' 等)
TARGET_TIME = "2026-12-04 00:00:00"  # 目标时间 (UTC)，自动转换为 YYYYMMDDHH 传入 API
API_KEY = "M3joN9aZUnczOQV7oAmyx5hoAj" # 26位用户 API Key
PROVINCE_LABEL_SWITCH = "off"        # 开关控制：设为 "on" 标注省名，设为 "off" 则不标注省名

# 气象变量全称与单位映射（简称 -> 英文全称, 单位）
# 简称 -> {"long_name": 全称, "units": 单位, "description": 定义说明}
VAR_META_MAP = {
    "t2m": {
        "long_name": "2 metre temperature",
        "units": "℃",
        "description": "Air temperature at 2 metres above the surface",
    },
    "d2m": {
        "long_name": "2 metre dewpoint temperature",
        "units": "℃",
        "description": "Dewpoint temperature at 2 metres above the surface",
    },
    "skt": {
        "long_name": "Skin temperature",
        "units": "℃",
        "description": "Skin temperature of the earth's surface",
    },
    "u10": {
        "long_name": "10 metre U wind component",
        "units": "m/s",
        "description": "Eastward component of 10-metre wind speed (positive = east)",
    },
    "v10": {
        "long_name": "10 metre V wind component",
        "units": "m/s",
        "description": "Northward component of 10-metre wind speed (positive = north)",
    },
    "u100": {
        "long_name": "100 metre U wind component",
        "units": "m/s",
        "description": "Eastward component of 100-metre wind speed",
    },
    "v100": {
        "long_name": "100 metre V wind component",
        "units": "m/s",
        "description": "Northward component of 100-metre wind speed",
    },
    "fg10": {
        "long_name": "10 metre wind speed of gust",
        "units": "m/s",
        "description": "Peak wind speed of gust at 10 metres",
    },
    "msl": {
        "long_name": "Mean sea level pressure",
        "units": "hPa",
        "description": "Mean sea level pressure",
    },
    "sp": {
        "long_name": "Surface pressure",
        "units": "hPa",
        "description": "Surface atmospheric pressure",
    },
    "tp": {
        "long_name": "Total precipitation",
        "units": "mm",
        "description": "Total precipitation (liquid and solid water equivalent)",
    },
    "sf": {
        "long_name": "Snowfall",
        "units": "mm",
        "description": "Snowfall (water equivalent depth)",
    },
    "sd": {
        "long_name": "Snow depth",
        "units": "mm",
        "description": "Snow depth (physical depth or water equivalent)",
    },
    "ro": {
        "long_name": "Runoff",
        "units": "mm",
        "description": "Total runoff (surface and sub-surface runoff)",
    },
    "tcc": {
        "long_name": "Total cloud cover",
        "units": "0-1",
        "description": "Total cloud cover (fraction of column covered by clouds)",
    },
    "ssrd": {
        "long_name": "Surface solar radiation downwards",
        "units": "W/m²",
        "description": "Surface solar radiation downwards (short-wave)",
    },
    "strd": {
        "long_name": "Surface thermal radiation downwards",
        "units": "W/m²",
        "description": "Surface thermal radiation downwards (long-wave)",
    },
    "ssr": {
        "long_name": "Surface net solar radiation",
        "units": "W/m²",
        "description": "Surface net solar radiation",
    },
    "str": {
        "long_name": "Surface net thermal radiation",
        "units": "W/m²",
        "description": "Surface net thermal radiation",
    },
    "ttr": {
        "long_name": "Top net thermal radiation",
        "units": "W/m²",
        "description": "Top net thermal radiation",
    },
    "mucape": {
        "long_name": "Most-unstable convective available potential energy",
        "units": "J/kg",
        "description": "Most-unstable convective available potential energy (severe weather potential)",
    },
    "tcw": {
        "long_name": "Total column water",
        "units": "kg/m²",
        "description": "Total column water (total mass of water in all phases)",
    },
    "tcwv": {
        "long_name": "Total column vertically-integrated water vapour",
        "units": "kg/m²",
        "description": "Total column vertically-integrated water vapour (precipitable water)",
    },
}

# ==========================================
# 🔧 解决 Matplotlib 中文乱码与负号显示问题
# ==========================================
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUTPUT_DIR = "./figures"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs("./data", exist_ok=True)


# ==========================================
# 2. 构建 API 请求并解析 grid_data 与 metadata
# ==========================================
def parse_datetime_flexible(dt_str):
    """解析常见日期时间字符串为 datetime 对象。"""
    cleaned = str(dt_str).strip().replace("T", " ").replace("Z", "")
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y%m%d%H%M%S",
        "%Y%m%d%H%M",
        "%Y%m%d%H",
    ):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    raise ValueError(f"无法解析时间格式: {dt_str}")


def format_api_time(target_time_str):
    """将 'YYYY-MM-DD HH:MM:SS'（或常见时间字符串）转为 API 所需的 YYYYMMDDHH。"""
    cleaned = target_time_str.strip().replace("T", " ").replace("Z", "")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y%m%d%H%M%S", "%Y%m%d%H%M", "%Y%m%d%H"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y%m%d%H%M")
        except ValueError:
            continue
    raise ValueError(f"无法解析 TARGET_TIME 格式: {target_time_str}")


API_BASE_URL = "https://global-weather-data.com/api/grid_forecast"
time_param = format_api_time(TARGET_TIME)

url = (
    f"{API_BASE_URL}/{LON_RANGE[0]}/{LON_RANGE[1]}/"
    f"{LAT_RANGE[0]}/{LAT_RANGE[1]}/{time_param}/{VARIABLE}/{API_KEY}"
)

print(f"正在请求变量 [{VARIABLE}] 在范围 {LON_RANGE}, {LAT_RANGE} ({TARGET_TIME}) 的网格数据...")
resp = requests.get(url, timeout=60)
resp.raise_for_status()
payload = resp.json()

if payload.get("status") != "success":
    raise RuntimeError(f"API 返回非成功状态: {payload}")

metadata = payload.get("metadata", {})
raw_grid = payload.get("grid_data")
if raw_grid is None:
    raise KeyError("API 返回结果中缺少 'grid_data' 字段。")

grid_custom = np.asarray(raw_grid, dtype=float)
if grid_custom.ndim != 2:
    raise ValueError(f"期望 'grid_data' 为二维数组，实际维度为 {grid_custom.shape}")

# 优先使用 metadata 中的范围与维度信息进行坐标对齐
meta_lon_range = metadata.get("lon_range", LON_RANGE)
meta_lat_range = metadata.get("lat_range", LAT_RANGE)
valid_time_str = str(metadata.get("target_time", TARGET_TIME))

# 起报时间为当前系统时间的 00:00:00，预报时间为 TARGET_TIME（或 metadata.target_time）
init_dt = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
valid_dt = parse_datetime_flexible(valid_time_str)

init_time_formatted = init_dt.strftime("%Y-%m-%d %H:%M:%S")
valid_time_formatted = valid_dt.strftime("%Y-%m-%d %H:%M:%S")
lead_hours = int((valid_dt - init_dt).total_seconds() // 3600)

var_info = VAR_META_MAP.get(
    VARIABLE,
    {"long_name": VARIABLE, "units": "", "description": ""},
)

var_full_name = str(metadata.get("long_name") or metadata.get("variable_name") or var_info["long_name"])
var_units = str(metadata.get("units") or metadata.get("unit") or var_info["units"])
var_description = var_info["description"]

n_lats, n_lons = grid_custom.shape
lons = np.linspace(float(meta_lon_range[0]), float(meta_lon_range[1]), n_lons)
lats = np.linspace(float(meta_lat_range[0]), float(meta_lat_range[1]), n_lats)

# 若返回的纬度为从北到南递减，翻转至从南到北递增，与 lats 保持一致
if len(lats) > 1 and lats[0] > lats[-1]:
    lats = lats[::-1]
    grid_custom = grid_custom[::-1, :]

print(
    f"已获取网格数据 | shape={grid_custom.shape} | "
    f"已用配额次数={payload.get('grid_forecast_api_used_count', 'N/A')} | "
    f"数值区间=[{np.nanmin(grid_custom):.4g}, {np.nanmax(grid_custom):.4g}]"
)

# ==========================================
# 3. 动态生成网格坐标与绘图范围（保持原有布局与样式）
# ==========================================
Lon, Lat = np.meshgrid(lons, lats)

fig = plt.figure(figsize=(10, 8), dpi=300)
ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())

# 动态设置地图显示范围
ax.set_extent([LON_RANGE[0], LON_RANGE[1], LAT_RANGE[0], LAT_RANGE[1]], crs=ccrs.PlateCarree())

# ==========================================
# 4. 绘制平滑色斑图 (levels 设为 35，兼顾丝滑与渲染速度)
# ==========================================
im = ax.contourf(
    Lon,
    Lat,
    grid_custom,
    levels=35,
    transform=ccrs.PlateCarree(),
    cmap="Spectral_r",
    extend="both",
)

# 添加基础自然地理底图
ax.add_feature(cfeature.COASTLINE.with_scale("50m"), linewidth=0.8, edgecolor="#333333")
ax.add_feature(cfeature.LAND, facecolor="#f8f9fa")
ax.add_feature(cfeature.OCEAN, facecolor="#e6f2f8")

# ==========================================
# 5. 本地缓存加载全国省级行政区划边界与省份名称标注（受开关控制）
# ==========================================
req_bbox = box(LON_RANGE[0], LAT_RANGE[0], LON_RANGE[1], LAT_RANGE[1])
local_geojson_path = "./data/china_provinces.json"

try:
    if not os.path.exists(local_geojson_path):
        print("正在联网下载全国省级行政区划边界到本地缓存...")
        china_geojson_url = "https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json"
        gdf_provinces = gpd.read_file(china_geojson_url)
        gdf_provinces.to_file(local_geojson_path, driver="GeoJSON")
    else:
        gdf_provinces = gpd.read_file(local_geojson_path)

    # 筛选与当前视野相交的省份
    intersect_provs = gdf_provinces[gdf_provinces.intersects(req_bbox)]

    # 绘制省级边界线
    intersect_provs.boundary.plot(
        ax=ax,
        transform=ccrs.PlateCarree(),
        color="#333333",
        linewidth=0.7,
        linestyle="-",
    )

    # 只有当开关设为 "on" 时才标注省名
    if PROVINCE_LABEL_SWITCH.lower() == "on":
        for _, prov in intersect_provs.iterrows():
            name = prov.get("name", "")
            geom = prov.geometry
            if geom is not None:
                centroid = geom.centroid
                if LON_RANGE[0] <= centroid.x <= LON_RANGE[1] and LAT_RANGE[0] <= centroid.y <= LAT_RANGE[1]:
                    ax.text(
                        centroid.x,
                        centroid.y,
                        name,
                        transform=ccrs.PlateCarree(),
                        fontsize=5.5,
                        color="#333333",
                        alpha=0.8,
                        ha="center",
                        va="center",
                        bbox=dict(
                            boxstyle="round,pad=0.12",
                            facecolor="white",
                            alpha=0.35,
                            edgecolor="none",
                        ),
                    )
except Exception as e:
    print(f"加载行政边界失败: {e}")

# ==========================================
# 6. 经纬度网格、图例与标题
# ==========================================
gl = ax.gridlines(draw_labels=True, linewidth=0.5, color="gray", alpha=0.6, linestyle=":")
gl.top_labels = False
gl.right_labels = False
gl.xlabel_style = {"size": 9}
gl.ylabel_style = {"size": 9}

cbar_label_text = (
    f"{var_full_name} ({VARIABLE}) [{var_units}]"
    if var_units
    else f"{var_full_name} ({VARIABLE})"
)
cbar = plt.colorbar(im, ax=ax, orientation="horizontal", pad=0.05, aspect=55, shrink=0.8)
cbar.set_label(cbar_label_text, fontsize=9, fontweight="bold")
cbar.ax.tick_params(labelsize=8)

ax.set_title("ECMWF Grid Forecast From Global Weather Data", fontsize=12, pad=22, fontweight="bold")
subtitle_text = (
    f"Init Time: {init_time_formatted} | "
    f"Valid Time: {valid_time_formatted} | "
    f"Forecast Lead: {lead_hours:+d}h | "
    f"Source: global-weather-data.com"
)
ax.text(
    0.5,
    1.02,
    subtitle_text,
    transform=ax.transAxes,
    ha="center",
    va="bottom",
    fontsize=7.5,
    color="#444444",
)

# 先绘制一次画布，动态获取 legend 标题下边缘像素坐标，确保底部小字紧挨其下方且绝不压盖
fig.canvas.draw()
renderer = fig.canvas.get_renderer()
label_bbox = cbar.ax.xaxis.label.get_window_extent(renderer=renderer)
cbar_bbox = cbar.ax.get_window_extent(renderer=renderer)
bottom_px = min(label_bbox.y0, cbar_bbox.y0) - 4  # 向下留出 4px 紧凑间距
_, bottom_fig_y = fig.transFigure.inverted().transform((0, bottom_px))

fig.text(
    0.5,
    bottom_fig_y,
    "Data API supported by Global Weather Data: https://global-weather-data.com/",
    ha="center",
    va="top",
    fontsize=7.5,
    color="#555555",
)

# 动态生成文件名并保存至 figures 文件夹
safe_time = valid_time_str.replace(":", "").replace(" ", "_")
output_path = os.path.join(OUTPUT_DIR, f"{VARIABLE}_{safe_time}.png")
plt.savefig(output_path, bbox_inches="tight", dpi=300)
plt.close()

print(f"✅ 高效色斑图已成功保存至: {output_path}")