"""只插入球员数据"""
import pymysql

conn = pymysql.connect(host='localhost', user='root', password='123456', database='floorball', charset='utf8mb4')
cur = conn.cursor()

cur.execute("DELETE FROM players")
cur.execute("ALTER TABLE players AUTO_INCREMENT = 1")
conn.commit()
print("Cleared players")

players = [
    (1, "Stephen Curry", "/playerdatabase/photos/curry.jpg", "Red Player"),
    (2, "Kevin Durant", "/playerdatabase/photos/durant.jpg", "Red Player"),
    (3, "LeBron James", "/playerdatabase/photos/lebron.jpg", "Red Player"),
    (4, "Jayson Tatum", "/playerdatabase/photos/tatum.jpg", "Red Player"),
    (5, "Luka Doncic", "/playerdatabase/photos/doncic.jpg", "Blue Player"),
    (6, "Nikola Jokic", "/playerdatabase/photos/jokic.jpg", "Blue Player"),
    (7, "Anthony Edwards", "/playerdatabase/photos/ant.jpg", "Blue Player"),
    (8, "Victor Wembanyama", "/playerdatabase/photos/wemby.jpg", "Blue Player"),
]

for p in players:
    cur.execute(
        "INSERT INTO players (playerId, playerName, playerPhoto, playerRole, videoUuids) VALUES (%s, %s, %s, %s, %s)",
        (p[0], p[1], p[2], p[3], "[]")
    )

conn.commit()
print(f"Inserted {len(players)} players")

cur.execute("SELECT COUNT(*) FROM players")
print("Verified count:", cur.fetchone()[0])
conn.close()
