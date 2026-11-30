import os
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
import xarray as xr
from scipy.interpolate import CubicSpline
from query_data_from_zarr import ZARR_PATH, query_point_timeseries

# ==================== 用户自定义参数配置 ====================
TARGET_LON = 110.40  # 目标经度
TARGET_LAT = 22.90  # 目标纬度
TARGET_VARIABLES = [
            't2m', 'd2m', 'skt',
            'u10', 'v10', 'u100', 'v100', 'fg10',
            'msl', 'sp',
            'tp', 'sf', 'sd', 'ro',
            'tcc',
            'ssrd', 'strd', 'ttr', 'ssr', 'str',
            'mucape',
            'tcw', 'tcwv'
            ]
# ==========================================================

# 解决 Matplotlib 中文与负号显示
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

# 1. 查询某个坐标点多个变量的 360 小时预报时间序列
df_point = query_point_timeseries(
    lon=TARGET_LON,
    lat=TARGET_LAT,
    variables=TARGET_VARIABLES
)

# 2. 从 Zarr 元数据中自动提取每个变量的长名称 (long_name) 与单位 (units) 及起报时间 (forecast_reference_time)
var_meta = {}
init_time_str = "N/A"
try:
    with xr.open_zarr(ZARR_PATH) as ds:
        for col in df_point.columns:
            if col in ds.data_vars:
                attrs = ds[col].attrs
                lname = attrs.get('long_name', col)
                units = attrs.get('units', '')
                var_meta[col] = (lname, units)

        # 提取起报时间
        if 'forecast_reference_time' in ds:
            init_val = ds['forecast_reference_time'].values
            init_dt = pd.to_datetime(init_val.item() if init_val.ndim == 0 else init_val[0])
            init_time_str = init_dt.strftime('%Y-%m-%d %H:%M UTC')
            print(init_time_str)
        elif 'time' in ds:
            init_dt = pd.to_datetime(ds['time'].values[0])
            init_time_str = init_dt.strftime('%Y-%m-%d %H:%M UTC')
except Exception as e:
    print(f"读取元数据警告: {e}")


def clean_unit_string(unit_str):
    """规范化气象单位字符串"""
    if not unit_str:
        return ''
    u = str(unit_str)
    u = u.replace('**-1', '^-1').replace('**-2', '^-2').replace('**2', '²').replace('**3', '³')
    return u


# 3. 对时间序列进行 CubicSpline（三次样条插值）加密为 1 小时间隔
def smooth_time_series_cubic(df, freq='1h'):
    t_orig = df.index.astype(np.int64) / 1e9  # 转为秒级时间戳
    t_start, t_end = t_orig[0], t_orig[-1]
    step_sec = 3600 if freq == '1h' else 1800
    t_fine = np.arange(t_start, t_end + 1, step_sec)
    t_fine_dt = pd.to_datetime(t_fine * 1e9)

    smooth_dict = {}
    for col in df.columns:
        vals = df[col].values
        valid_mask = ~np.isnan(vals)
        if np.sum(valid_mask) > 3:
            # 💡 使用 CubicSpline 三次样条插值
            cs = CubicSpline(t_orig[valid_mask], vals[valid_mask])
            smooth_dict[col] = cs(t_fine)
        else:
            smooth_dict[col] = pd.Series(vals, index=df.index).reindex(t_fine_dt, method='nearest').values
    return pd.DataFrame(smooth_dict, index=t_fine_dt)


# 获得平滑后的 DataFrame
df_smooth = smooth_time_series_cubic(df_point, freq='1h')

# 4. 颜色与布局配置 (变量垂直堆叠)
colors = plt.cm.tab20(np.linspace(0, 1, len(df_point.columns)))
variables = list(df_point.columns)
n_vars = len(variables)

fig, axes = plt.subplots(
    nrows=n_vars,
    ncols=1,
    sharex=True,
    figsize=(14, 1.4 * n_vars),
    dpi=300
)

if n_vars == 1:
    axes = [axes]

# 5. 循环绘制每个变量
for i, var in enumerate(variables):
    ax = axes[i]
    data_raw = df_point[var]
    data_smooth = df_smooth[var]

    lname, raw_units = var_meta.get(var, (var, ''))
    clean_units = clean_unit_string(raw_units)
    ylabel_str = f"{lname}\n({clean_units})" if clean_units else lname
    color = colors[i]

    # 绘制平滑曲线与阴影
    ax.plot(
        df_smooth.index,
        data_smooth,
        color=color,
        linewidth=1.6,
        label=lname
    )
    ax.fill_between(df_smooth.index, data_smooth, color=color, alpha=0.12)

    # 💡 严格设定纵坐标轴范围为该变量实际的 [min, max] 范围 + 8% 缓冲带
    d_min, d_max = data_raw.min(), data_raw.max()
    span = d_max - d_min
    if span == 0:
        span = 1.0
    ax.set_ylim(d_min - span * 0.08, d_max + span * 0.08)

    # 纵坐标标签与网格
    ax.set_ylabel(ylabel_str, fontsize=7.5, fontweight='bold', rotation=0, ha='right', va='center')
    ax.yaxis.set_label_coords(-0.08, 0.5)
    ax.grid(True, linestyle='--', alpha=0.4, color='gray')
    ax.tick_params(axis='y', labelsize=7.5)

    # 脊柱美化
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

# 6. 密集设置 X 轴时间刻度 (每 12 小时一个主刻度，每 3 小时一个辅刻度)
last_ax = axes[-1]
last_ax.xaxis.set_major_locator(mdates.HourLocator(interval=12))
last_ax.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d\n%H:%M'))
last_ax.xaxis.set_minor_locator(mdates.HourLocator(interval=3))

# 💡 严格将 X 轴边界设为所读取数据的起始与截止时间
last_ax.set_xlim(df_point.index[0], df_point.index[-1])

last_ax.set_xlabel('Valid Time (UTC)', fontsize=9, fontweight='bold')
last_ax.tick_params(axis='x', labelsize=8)

# 7. 动态生成包含起报时间、有效预报范围与时间间隔的标题（自动嵌入 TARGET_LON, TARGET_LAT）
valid_start_str = df_point.index[0].strftime('%Y-%m-%d %H:%M')
valid_end_str = df_point.index[-1].strftime('%Y-%m-%d %H:%M UTC')

title_text = (
    f"ECMWF 360-Hour Forecast | Lon: {TARGET_LON:.2f}°, Lat: {TARGET_LAT:.2f}°\n"
    f"Init Time: {init_time_str}  |  Valid Range: {valid_start_str} ~ {valid_end_str}  |  Interval: 1h "
)
fig.suptitle(title_text, fontsize=10.5, fontweight='bold', y=1.015)

plt.tight_layout()
os.makedirs('./figures', exist_ok=True)
output_path = './figures/point_timeseries_multi_var_smooth.png'
plt.savefig(output_path, bbox_inches='tight', dpi=300)
plt.close()

print(f'✅ 优化后的多变量平滑时间序列图已成功保存至: {output_path}')