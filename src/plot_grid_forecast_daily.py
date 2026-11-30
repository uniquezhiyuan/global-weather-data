import os
from datetime import datetime, timedelta
import requests
import matplotlib.pyplot as plt
import numpy as np
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import geopandas as gpd
from shapely.geometry import box

# ==========================================
# 1. 集中配置查询与批量绘图参数
# ==========================================
LON_RANGE = (-180.0, 180.0)          # 经度范围 (lon_min, lon_max)
LAT_RANGE = (-90.0, 90.0)            # 纬度范围 (lat_min, lat_max)
VARIABLE = "ssrd"                    # 气象变量名
DATE_STR = "2026-12-04"              # 预报日期 (YYYY-MM-DD)
START_HOUR = 0                       # 起始小时 (0 ~ 23)
END_HOUR = 23                        # 结束小时 (0 ~ 23)
STEP_HOURS = 1                       # 时间步长（小时）
API_KEY = "M3joN9aZUnczOQV7oAmyx5hoAj" # 26位用户 API Key
PROVINCE_LABEL_SWITCH = "off"        # 开关控制：设为 "on" 标注省名，设为 "off" 则不标注省名

# 气象变量全称与单位映射（简称 -> {"long_name": 全称, "units": 单位, "description": 定义说明}）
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

API_BASE_URL = "https://global-weather-data.com/api/grid_forecast"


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
    """将时间字符串转为 API 所需格式。"""
    cleaned = target_time_str.strip().replace("T", " ").replace("Z", "")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y%m%d%H%M%S", "%Y%m%d%H%M", "%Y%m%d%H"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y%m%d%H%M")
        except ValueError:
            continue
    raise ValueError(f"无法解析 target_time 格式: {target_time_str}")


def load_intersect_provinces(lon_range, lat_range):
    """加载本地缓存的全国省级边界，并筛选与当前视野相交的省份。"""
    req_bbox = box(lon_range[0], lat_range[0], lon_range[1], lat_range[1])
    local_geojson_path = "./data/china_provinces.json"
    try:
        if not os.path.exists(local_geojson_path):
            print("正在联网下载全国省级行政区划边界到本地缓存...")
            china_geojson_url = "https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json"
            gdf_provinces = gpd.read_file(china_geojson_url)
            gdf_provinces.to_file(local_geojson_path, driver="GeoJSON")
        else:
            gdf_provinces = gpd.read_file(local_geojson_path)
        return gdf_provinces[gdf_provinces.intersects(req_bbox)]
    except Exception as e:
        print(f"加载行政边界失败: {e}")
        return None


def plot_single_forecast(target_time_str, intersect_provs):
    """查询单个时次数据并绘制色斑图保存至 ./figures。"""
    time_param = format_api_time(target_time_str)
    url = (
        f"{API_BASE_URL}/{LON_RANGE[0]}/{LON_RANGE[1]}/"
        f"{LAT_RANGE[0]}/{LAT_RANGE[1]}/{time_param}/{VARIABLE}/{API_KEY}"
    )

    print(f"正在请求变量 [{VARIABLE}] 在范围 {LON_RANGE}, {LAT_RANGE} ({target_time_str}) 的网格数据...")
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

    meta_lon_range = metadata.get("lon_range", LON_RANGE)
    meta_lat_range = metadata.get("lat_range", LAT_RANGE)
    valid_time_str = str(metadata.get("target_time", target_time_str))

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

    n_lats, n_lons = grid_custom.shape
    lons = np.linspace(float(meta_lon_range[0]), float(meta_lon_range[1]), n_lons)
    lats = np.linspace(float(meta_lat_range[0]), float(meta_lat_range[1]), n_lats)

    if len(lats) > 1 and lats[0] > lats[-1]:
        lats = lats[::-1]
        grid_custom = grid_custom[::-1, :]

    print(
        f"已获取网格数据 | shape={grid_custom.shape} | "
        f"已用配额次数={payload.get('grid_forecast_api_used_count', 'N/A')} | "
        f"数值区间=[{np.nanmin(grid_custom):.4g}, {np.nanmax(grid_custom):.4g}]"
    )

    Lon, Lat = np.meshgrid(lons, lats)

    fig = plt.figure(figsize=(10, 8), dpi=300)
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent([LON_RANGE[0], LON_RANGE[1], LAT_RANGE[0], LAT_RANGE[1]], crs=ccrs.PlateCarree())

    im = ax.contourf(
        Lon,
        Lat,
        grid_custom,
        levels=35,
        transform=ccrs.PlateCarree(),
        cmap="Spectral_r",
        extend="both",
    )

    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), linewidth=0.8, edgecolor="#333333")
    ax.add_feature(cfeature.LAND, facecolor="#f8f9fa")
    ax.add_feature(cfeature.OCEAN, facecolor="#e6f2f8")

    if intersect_provs is not None and not intersect_provs.empty:
        intersect_provs.boundary.plot(
            ax=ax,
            transform=ccrs.PlateCarree(),
            color="#333333",
            linewidth=0.7,
            linestyle="-",
        )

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

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    label_bbox = cbar.ax.xaxis.label.get_window_extent(renderer=renderer)
    cbar_bbox = cbar.ax.get_window_extent(renderer=renderer)
    bottom_px = min(label_bbox.y0, cbar_bbox.y0) - 4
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

    safe_time = valid_time_str.replace(":", "").replace(" ", "_")
    output_path = os.path.join(OUTPUT_DIR, f"{VARIABLE}_{safe_time}.png")
    plt.savefig(output_path, bbox_inches="tight", dpi=300)
    plt.close(fig)

    print(f"✅ 高效色斑图已成功保存至: {output_path}\n")


def main():
    intersect_provs = load_intersect_provinces(LON_RANGE, LAT_RANGE)
    start_dt = datetime.strptime(f"{DATE_STR} {START_HOUR:02d}:00:00", "%Y-%m-%d %H:%M:%S")
    end_dt = datetime.strptime(f"{DATE_STR} {END_HOUR:02d}:00:00", "%Y-%m-%d %H:%M:%S")

    current_dt = start_dt
    total_steps = int((end_dt - start_dt).total_seconds() // (STEP_HOURS * 3600)) + 1
    idx = 0

    while current_dt <= end_dt:
        idx += 1
        target_time_str = current_dt.strftime("%Y-%m-%d %H:%M:%S")
        print(f"--- [{idx}/{total_steps}] 处理时次: {target_time_str} ---")
        try:
            plot_single_forecast(target_time_str, intersect_provs)
        except Exception as e:
            print(f"❌ 时次 {target_time_str} 处理失败: {e}\n")
        current_dt += timedelta(hours=STEP_HOURS)

    print(f"🎉 批量任务完成！所有图片已保存至: {os.path.abspath(OUTPUT_DIR)}")


if __name__ == "__main__":
    main()