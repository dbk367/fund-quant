from src.data_ingestion.tushare_api import fund_nav

# 验证 003816.OF 分红12元的真实性
df = fund_nav(ts_code='003816.OF', start_date='20170101', end_date='20180101')
print('=== 003816.OF 2017年净值历史 ===')
if df is not None and not df.empty:
    df = df.sort_values('nav_date')
    for _, row in df.tail(10).iterrows():
        print(f"  {row['nav_date']} unit={row['unit_nav']} accum={row['accum_nav']} adj={row['adj_nav']}")
else:
    print('  Tushare 返回空')
