import pandas as pd

parts = []
cols = ["ID", "Start_Time", "Start_Lat", "Start_Lng", "State"]
for c in pd.read_csv("data/raw/US_Accidents_March23.csv", usecols=cols, chunksize=200_000):
    parts.append(c[(c.State == "TX")
                   & c.Start_Lat.between(29.7154, 29.8054)
                   & c.Start_Lng.between(-95.4215, -95.3181)])
df = pd.concat(parts)
df.to_parquet("data/processed/houston_raw.parquet")
print("rows:", len(df))
print(df.Start_Time.str[:4].value_counts().sort_index())
