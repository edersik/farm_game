import oracledb
import threading
import time
import queue
import traceback
class Database:
    def __init__(self,
                 dsn="localhost:1521/XE",
                 user="FARM_GAME",
                 password="farm123",
                 connect_timeout=4.0):
        self.conn = None
        self.object_names_map = {}
        result = {"conn": None, "err": None}
        def _do_connect():
            try:
                result["conn"] = oracledb.connect(user=user, password=password, dsn=dsn)
            except Exception as e:
                result["err"] = e
        t = threading.Thread(target=_do_connect, daemon=True)
        t.start()
        t.join(connect_timeout)
        if t.is_alive():
            raise TimeoutError(f"DB connect timeout after {connect_timeout} seconds")
        if result["err"]:
            raise result["err"]
        self.conn = result["conn"]
        self.conn.autocommit = True
        try:
            self.conn.stmtcachesize = 50
        except Exception:
            pass
        try:
            self.conn.call_timeout = 30000
        except Exception:
            pass
        print("[DB] Connected successfully.")
    def _call_func_varchar(self, func_name: str, args: list):
        cur = self.conn.cursor()
        try:
            return cur.callfunc(func_name, str, args)
        except Exception as e:
            try:
                self.conn.rollback()
            except Exception:
                pass
            msg = str(e)
            msg = msg.splitlines()[0] if msg else "DB Error"
            print(f"[DB ERROR {func_name}]", msg)
            return msg
    def disconnect(self):
        try:
            if self.conn:
                try:
                    self.conn.close()
                except Exception:
                    pass
        finally:
            self.conn = None
    def _cleanup_farm_duplicates(self, session_id: int):
        try:
            farm_id = self.get_farm_id_by_session(session_id)
            if not farm_id:
                return
            cur = self.conn.cursor()
            cur.execute("""
                DELETE FROM farm_tiles
                 WHERE rowid IN (
                       SELECT rid FROM (
                           SELECT rowid AS rid,
                                  ROW_NUMBER() OVER (PARTITION BY farm_id, x, y ORDER BY rowid) rn
                             FROM farm_tiles
                            WHERE farm_id = :f
                       )
                       WHERE rn > 1
                 )
            """, {"f": int(farm_id)})
            self.conn.commit()
        except Exception:
            try:
                self.conn.rollback()
            except Exception:
                pass
    def _load_object_names(self):
        try:
            cur = self.conn.cursor()
            cur.execute("SELECT object_id, name FROM objects")
            return {r[0]: r[1] for r in cur.fetchall()}
        except Exception as e:
            print(f"[DB ERROR _load_object_names] {e}")
            return {}
    def get_username(self, user_id: int) -> str:
        try:
            cur = self.conn.cursor()
            sql = "SELECT username FROM users WHERE user_id = :u_id"
            cur.execute(sql, {"u_id": user_id})
            result = cur.fetchone()
            return result[0] if result else "Unknown farmer"
        except Exception as e:
            print(f"[ERROR get_username] {e}")
            return "Unknown farmer"
    def user_exists(self, username: str) -> bool:
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT COUNT(*)
                FROM users
                WHERE username = :u
            """, {"u": username})
            return cur.fetchone()[0] > 0
        except Exception as e:
            print("[DB ERROR user_exists]", e)
            return False
    def login_user(self, username: str, password: str):
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT user_id
                FROM users
                WHERE username = :u AND user_password = :p
            """, {"u": username, "p": password})
            row = cur.fetchone()
            if row:
                return row[0]
            return None
        except Exception as e:
            print("[DB ERROR login_user]", e)
            return None
    def register_user(self, username: str, password: str):
        u = (username or "").strip()
        p = password or ""
        if not u or not p:
            raise ValueError("Введите логин и пароль")
        if self.user_exists(u):
            raise ValueError("Этот фермер уже существует!")
        try:
            cur = self.conn.cursor()
            user_id = cur.callfunc(
                "farm_game.create_user_and_farm",
                oracledb.NUMBER,
                [u, p]
            )
            self.conn.commit()
            return int(user_id)
        except Exception as e:
            try:
                self.conn.rollback()
            except Exception:
                pass
            msg = str(e)
            code = None
            try:
                err = e.args[0]
                code = getattr(err, "code", None)
                if getattr(err, "message", None):
                    msg = err.message
            except Exception:
                pass
            print("[REGISTER ERROR]", "code=", code, "msg=", msg)
            up = msg.upper()
            if (code == 1 or "ORA-00001" in up) and ("USERS" in up and "USERNAME" in up):
                raise ValueError("Этот фермер уже существует!")
            raise RuntimeError("Ошибка регистрации: " + msg)
    def start_session_safe(self, user_id: int) -> dict | None:
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT session_id
                  FROM sessions
                 WHERE user_id = :u
                   AND status = 'ACTIVE'
                 ORDER BY start_time DESC
            """, {"u": int(user_id)})
            row = cur.fetchone()
            if row:
                session_id = int(row[0])
                self._cleanup_farm_duplicates(session_id)
                return self.get_world_data(session_id)
            out_var = cur.var(oracledb.NUMBER)
            cur.callproc("farm_game.start_session", [int(user_id), out_var])
            self.conn.commit()
            session_id = int(out_var.getvalue())
            self._cleanup_farm_duplicates(session_id)
            return self.get_world_data(session_id)
        except Exception as e:
            print("[DB ERROR start_session_safe]", e)
            return None
    def close_session(self, session_id):
        try:
            cur = self.conn.cursor()
            cur.callproc("farm_game.end_session", [session_id])
            print(f"Session {session_id} closed.")
        except Exception as e:
            print("[DB ERROR close_session]", e)
    def tick(self, session_id):
        try:
            cur = self.conn.cursor()
            cur.callproc("farm_game.tick_session", [session_id])
        except Exception as e:
            print("[DB ERROR tick]", e)
    def get_session_status(self, session_id: int) -> str:
        try:
            cur = self.conn.cursor()
            cur.execute("SELECT status FROM sessions WHERE session_id = :1", [session_id])
            row = cur.fetchone()
            return row[0] if row else "UNKNOWN"
        except Exception as e:
            print("[DB ERROR get_session_status]", e)
            return "ERROR"
    def get_session_day(self, session_id: int) -> int:
        try:
            cur = self.conn.cursor()
            cur.execute("SELECT current_day FROM sessions WHERE session_id = :sid", {"sid": int(session_id)})
            row = cur.fetchone()
            return int(row[0]) if row and row[0] is not None else 1
        except Exception as e:
            print("[DB ERROR get_session_day]", e)
            return 1
    def get_tile_data(self, session_id: int, x: int, y: int) -> dict:
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT
                    t.state,
                    r.resource_kind,
                    r.object_id,
                    r.growth_stage,
                    r.last_watered_day,
                    o.name
                FROM farm_tiles t
                JOIN sessions s ON s.farm_id = t.farm_id
                LEFT JOIN farm_resources r
                       ON r.farm_id = t.farm_id
                      AND r.x = t.x AND r.y = t.y
                      AND r.resource_kind = 'CROP'
                LEFT JOIN objects o ON o.object_id = r.object_id
                WHERE s.session_id = :sid
                  AND t.x = :x
                  AND t.y = :y
            """, {"sid": int(session_id), "x": int(x), "y": int(y)})
            row = cur.fetchone()
            if not row:
                return {}
            return {
                "state": row[0],
                "kind": row[1],
                "object_id": int(row[2]) if row[2] is not None else None,
                "stage": row[3],
                "last_watered_day": row[4],
                "name": row[5],
            }
        except Exception as e:
            print("[DB ERROR get_tile_data]", e)
            return {}
    def get_status_light(self, session_id: int) -> dict:
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT s.current_day, f.energy, s.season_id, s.weather_id, NVL(f.coins,0)
                FROM sessions s
                JOIN farms f ON f.farm_id = s.farm_id
                WHERE s.session_id = :sid
            """, {"sid": int(session_id)})
            r = cur.fetchone()
            if not r:
                return {}
            return {
                "CURRENT_DAY": int(r[0]),
                "ENERGY": int(r[1]),
                "SEASON": r[2],
                "WEATHER": r[3],
                "MONEY": float(r[4]),
            }
        except Exception as e:
            print("[DB ERROR get_status_light]", e)
            return {}
    def get_farm_id_by_session(self, session_id: int):
        try:
            cur = self.conn.cursor()
            cur.execute("SELECT farm_id FROM sessions WHERE session_id = :1", [session_id])
            row = cur.fetchone()
            return int(row[0]) if row else None
        except Exception as e:
            print("[DB ERROR get_farm_id_by_session]", e)
            return None
    def plow(self, session_id, x, y):
        try:
            cur = self.conn.cursor()
            result = cur.callfunc("farm_game.plow_tile", oracledb.STRING, [session_id, x, y])
            return result
        except Exception as e:
            error_message = str(e).splitlines()[0] if str(e) else "Unknown DB Error"
            print(f"[DB ERROR plow] {error_message}")
            return error_message
    def plant(self, session_id, seed_id, x, y):
        _old_to = getattr(self.conn, "call_timeout", 0)
        self.conn.call_timeout = 5000
        try:
            cur = self.conn.cursor()
            result = cur.callfunc("farm_game.plant_crop", oracledb.STRING,
                                  [session_id, seed_id, x, y])
            return result
        except Exception as e:
            error_message = str(e).splitlines()[0] if str(e) else "Unknown DB Error"
            print(f"[DB ERROR plant] {error_message}")
            return error_message
        finally:
            try:
                self.conn.call_timeout = _old_to
            except Exception:
                pass
    def water(self, session_id, x, y):
        _old_to = getattr(self.conn, "call_timeout", 0)
        self.conn.call_timeout = 5000
        try:
            cur = self.conn.cursor()
            result = cur.callfunc("farm_game.water_tile", oracledb.STRING,
                                  [session_id, x, y])
            return result
        except Exception as e:
            error_message = str(e).splitlines()[0] if str(e) else "Unknown DB Error"
            print(f"[DB ERROR water] {error_message}")
            return error_message
        finally:
            try:
                self.conn.call_timeout = _old_to
            except Exception:
                pass
    def harvest(self, session_id, x, y):
        _old_to = getattr(self.conn, "call_timeout", 0)
        self.conn.call_timeout = 5000
        try:
            cur = self.conn.cursor()
            result = cur.callfunc("farm_game.harvest_tile", oracledb.STRING,
                                  [session_id, x, y])
            return result
        except Exception as e:
            error_message = str(e).splitlines()[0] if str(e) else "Unknown DB Error"
            print(f"[DB ERROR harvest] {error_message}")
            return error_message
        finally:
            try:
                self.conn.call_timeout = _old_to
            except Exception:
                pass
    def _animal_row_exists(self, session_id: int, x: int, y: int) -> bool:
        try:
            farm_id = self.get_farm_id_by_session(session_id)
            if not farm_id:
                return False
            cur = self.conn.cursor()
            cur.execute(
                """
                SELECT 1
                  FROM farm_resources
                 WHERE farm_id = :f
                   AND resource_kind = 'ANIMAL'
                   AND x = :x AND y = :y
                 FETCH FIRST 1 ROWS ONLY
                """,
                {"f": int(farm_id), "x": int(x), "y": int(y)},
            )
            return cur.fetchone() is not None
        except Exception:
            return False
    def feed_animal(self, session_id, x, y):
        if not self._animal_row_exists(session_id, x, y):
            return "ANIMAL_NOT_FOUND"
        res = self._call_func_varchar("farm_game.feed_animal", [int(session_id), int(x), int(y)])
        if isinstance(res, str) and "ORA-01403" in res:
            return "Нет корма. Купи или скрафть предмет «Корм» и попробуй снова."
        return res
    def collect_animal_product(self, session_id, x, y):
        if not self._animal_row_exists(session_id, x, y):
            return "ANIMAL_NOT_FOUND"
        _prev_ct = getattr(self.conn, "call_timeout", None)
        try:
            try:
                if _prev_ct is not None:
                    self.conn.call_timeout = 8000
            except Exception:
                pass
            cur = self.conn.cursor()
            cur.callproc("farm_game.collect_animal_product", [int(session_id), int(x), int(y)])
            return "OK"
        except Exception as e:
            msg = str(e).splitlines()[0] if str(e) else "DB Error"
            if msg.startswith("ORA-200"):
                return msg
            if "ORA-01403" in msg:
                return "ANIMAL_NOT_FOUND"
            print("[DB ERROR collect_animal_product]", msg)
            return msg
        finally:
            try:
                if _prev_ct is not None:
                    self.conn.call_timeout = _prev_ct
            except Exception:
                pass
    def apply_fertilizer(self, session_id, x, y):
        return self._call_func_varchar("farm_game.apply_fertilizer", [session_id, x, y])
    def apply_drip_irrigation(self, session_id, x, y):
        return self._call_func_varchar("farm_game.apply_drip_irrigation", [session_id, x, y])
    def build_structure(self, session_id, object_id, x, y):
        return self._call_func_varchar("farm_game.build_structure", [session_id, object_id, x, y])
    def upgrade_house(self, session_id):
        return self._call_func_varchar("farm_game.upgrade_house", [session_id])
    def upgrade_building(self, session_id, building_object_id):
        return self._call_func_varchar("farm_game.upgrade_building", [session_id, building_object_id])
    def upgrade_tool(self, session_id, tool_object_id_or_name):
        if isinstance(tool_object_id_or_name, int):
            tool_name = self.get_object_name_by_id(tool_object_id_or_name)
        else:
            tool_name = str(tool_object_id_or_name).strip()
        return self._call_func_varchar("farm_game.upgrade_tool", [session_id, tool_name])
    def craft_item(self, session_id, recipe_id):
        return self._call_func_varchar("farm_game.craft_item", [session_id, recipe_id])
    def buy_item(self, session_id: int, object_id: int, qty: int = 1):
        try:
            cur = self.conn.cursor()
            farm_id = self.get_farm_id_by_session(session_id)
            if not farm_id:
                return False, "Session not found"
            cur.execute("""
                SELECT NVL(base_price, 0), NVL(price_modifier, 1)
                FROM store_items
                WHERE object_id = :1
            """, [object_id])
            row = cur.fetchone()
            if not row:
                return False, "Item not in store"
            base_price = float(row[0])
            modifier = float(row[1])
            total_price = base_price * modifier * qty
            cur.execute("SELECT NVL(coins, 0) FROM farms WHERE farm_id = :1", [farm_id])
            coins = float(cur.fetchone()[0])
            if coins < total_price:
                return False, "Not enough coins"
            cur.execute("""
                UPDATE farms
                SET coins = coins - :p
                WHERE farm_id = :f
            """, p=total_price, f=farm_id)
            cur.execute("""
                INSERT INTO farm_resources (
                    session_id, farm_id, resource_kind, object_id, quantity, x, y
                )
                VALUES (:sid, :fid, 'INVENTORY', :oid, :q, NULL, NULL)
            """, sid=session_id, fid=farm_id, oid=object_id, q=qty)
            return True, f"Bought: {qty} items. For {total_price} coins."
        except Exception as e:
            print("[DB ERROR buy_item]", e)
            return False, str(e)
    def sell_item(self, session_id, object_id, qty=1):
        return self._call_func_varchar("farm_game.sell_item", [session_id, object_id, qty])
    def get_seed_names_and_ids(self):
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT o.object_id, o.name
                FROM objects o
                WHERE o.object_type = 'SEED'
            """)
            return {r[0]: r[1] for r in cur.fetchall()}
        except Exception as e:
            print("[DB ERROR get_seed_names_and_ids]", e)
            return {}
    def get_seed_inventory(self, session_id):
        farm_id = self.get_farm_id_by_session(session_id)
        cur = self.conn.cursor()
        cur.execute("""
            SELECT
                o.object_id AS object_id,
                o.name      AS name,
                fr.quantity AS quantity
            FROM farm_resources fr
            JOIN objects o ON o.object_id = fr.object_id
            WHERE fr.farm_id = :f
              AND fr.resource_kind = 'INVENTORY'
              AND o.object_type = 'SEED'
              AND NVL(fr.quantity,0) > 0
            ORDER BY o.name
        """, {"f": farm_id})
        rows = cur.fetchall()
        return [{"object_id": r[0], "name": r[1], "quantity": r[2]} for r in rows]
    def consume_seed(self, session_id: int, seed_object_id: int, qty: int = 1):
        try:
            cur = self.conn.cursor()
            cur.execute("""
                UPDATE farm_resources
                SET quantity = quantity - :q
                WHERE session_id = :sid
                  AND resource_kind = 'SEED'
                  AND object_id = :oid
                  AND x IS NULL AND y IS NULL
                  AND quantity >= :q
            """, sid=session_id, oid=seed_object_id, q=qty)
            if cur.rowcount == 0:
                return False
            cur.execute("""
                DELETE FROM farm_resources
                WHERE session_id = :sid
                  AND resource_kind = 'SEED'
                  AND object_id = :oid
                  AND x IS NULL AND y IS NULL
                  AND quantity <= 0
            """, sid=session_id, oid=seed_object_id)
            return True
        except Exception as e:
            print("[DB ERROR consume_seed]", e)
            return False
    def get_store_items(self, object_types=None):
        if not object_types:
            object_types = ["SEED"]
        object_types = [str(t).strip().upper() for t in object_types if str(t).strip()]
        if not object_types:
            object_types = ["SEED"]
        placeholders = ", ".join([f":t{i}" for i in range(len(object_types))])
        bind = {f"t{i}": t for i, t in enumerate(object_types)}
        cur = self.conn.cursor()
        store_items_exists = False
        try:
            cur.execute("SELECT 1 FROM store_items WHERE 1=0")
            store_items_exists = True
        except Exception:
            store_items_exists = False
        if store_items_exists:
            sql = f"""
                SELECT
                    o.object_id,
                    o.name,
                    TRIM(UPPER(o.object_type)) AS object_type,
                    NVL(si.base_price, NVL(o.base_buy_price, 0)) AS base_price,
                    NVL(si.price_modifier, 1) AS price_modifier
                FROM objects o
                LEFT JOIN store_items si ON si.object_id = o.object_id
                WHERE TRIM(UPPER(o.object_type)) IN ({placeholders})
                ORDER BY o.name
            """
        else:
            sql = f"""
                SELECT
                    o.object_id,
                    o.name,
                    TRIM(UPPER(o.object_type)) AS object_type,
                    NVL(o.base_buy_price, 0) AS base_price,
                    1 AS price_modifier
                FROM objects o
                WHERE TRIM(UPPER(o.object_type)) IN ({placeholders})
                ORDER BY o.name
            """
        try:
            cur.execute(sql, bind)
            rows = cur.fetchall()
        except Exception as e:
            print("[SHOP][DB ERROR get_store_items]", str(e).splitlines()[0])
            return []
        items = []
        for r in rows:
            items.append({
                "object_id": int(r[0]),
                "name": r[1],
                "type": (r[2] or "").strip().upper(),
                "price": float(r[3] or 0),
                "modifier": float(r[4] or 1),
            })
        print(f"[SHOP] loaded {len(items)} items for {object_types} (store_items={'YES' if store_items_exists else 'NO'})")
        return items
    def buy_item_oracle(self, session_id: int, object_id: int, qty: int = 1):
        return self._call_func_varchar("farm_game.buy_item", [session_id, object_id, qty])
    def get_inventory_items(self, session_id: int):
        farm_id = self.get_farm_id_by_session(session_id)
        cur = self.conn.cursor()
        cur.execute("""
            SELECT
                o.object_id,
                o.name,
                fr.quantity,
                NVL(o.base_sell_price, 0) AS sell_price
            FROM farm_resources fr
            JOIN objects o ON o.object_id = fr.object_id
            WHERE fr.farm_id = :f
              AND fr.resource_kind = 'INVENTORY'
              AND NVL(fr.quantity,0) > 0
            ORDER BY o.name
        """, {"f": farm_id})
        return [{"object_id": r[0], "name": r[1], "quantity": int(r[2]), "sell_price": float(r[3])} for r in cur.fetchall()]
    def get_object_name_by_id(self, object_id: int) -> str:
        if not self.object_names_map:
            self.object_names_map = self._load_object_names()
        return self.object_names_map.get(object_id, "UNKNOWN_OBJECT")
    def get_objects_for_rendering(self, farm_id: int) -> list:
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT object_id, x, y
                FROM farm_resources
                WHERE farm_id = :f
                  AND resource_kind IN ('BUILDING', 'BUILDINGS', 'STRUCTURE')
                  AND x IS NOT NULL AND y IS NOT NULL
                ORDER BY x, y
            """, {"f": farm_id})
            objects = []
            for r in cur.fetchall():
                objects.append({
                    "OBJECT_ID": self.get_object_name_by_id(r[0]),
                    "x": r[1],
                    "y": r[2],
                })
            return objects
        except Exception as e:
            print("[DB ERROR get_objects_for_rendering]", e)
            return []
    def get_buildings(self, session_id):
        farm_id = self.get_farm_id_by_session(session_id)
        cur = self.conn.cursor()
        cur.execute("""
            SELECT
                b.object_id,
                b.x,
                b.y,
                b.width,
                b.height,
                b.building_level,
                o.name
            FROM farm_buildings b
            JOIN objects o ON o.object_id = b.object_id
            WHERE b.farm_id = :f
            ORDER BY b.y, b.x
        """, {"f": farm_id})
        rows = cur.fetchall()
        print("[DB] buildings:", rows)
        return rows
    def get_buildings_for_render(self, session_id: int):
        farm_id = self.get_farm_id_by_session(session_id)
        cur = self.conn.cursor()
        cur.execute("""
            SELECT
                b.x, b.y, b.width, b.height, b.building_level,
                o.name
            FROM farm_buildings b
            JOIN objects o ON o.object_id = b.object_id
            WHERE b.farm_id = :f
            ORDER BY b.y, b.x
        """, {"f": farm_id})
        rows = cur.fetchall()
        return [
            {"x": r[0], "y": r[1], "w": r[2], "h": r[3], "lvl": r[4], "name": r[5]}
            for r in rows
        ]
    def get_crops_for_render(self, session_id: int):
        farm_id = self.get_farm_id_by_session(session_id)
        cur = self.conn.cursor()
        cur.execute("""
            SELECT fr.x, fr.y, fr.growth_stage, fr.planted_day, fr.last_watered_day,
                   o.name
            FROM farm_resources fr
            JOIN objects o ON o.object_id = fr.object_id
            WHERE fr.farm_id = :f
              AND fr.resource_kind = 'CROP'
              AND fr.x IS NOT NULL AND fr.y IS NOT NULL
            ORDER BY fr.y, fr.x
        """, {"f": farm_id})
        rows = cur.fetchall()
        return [
            {"x": r[0], "y": r[1], "stage": r[2], "planted_day": r[3], "last_watered_day": r[4], "name": r[5]}
            for r in rows
        ]
    def get_storage_items(self, session_id: int):
        farm_id = self.get_farm_id_by_session(session_id)
        cur = self.conn.cursor()
        cur.execute("""
            SELECT o.name, fr.quantity
              FROM farm_resources fr
              JOIN objects o ON o.object_id = fr.object_id
             WHERE fr.farm_id = :f
               AND fr.resource_kind IN ('INVENTORY', 'STORAGE')
               AND NVL(fr.quantity,0) > 0
             ORDER BY o.name
        """, {"f": int(farm_id)})
        return [{"name": n, "quantity": int(q)} for (n, q) in cur.fetchall()]
    def get_recipes(self):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT r.recipe_id,
                   o.name
              FROM recipes r
              JOIN objects o ON o.object_id = r.product_id
             ORDER BY r.recipe_id
        """)
        return [{"id": int(rid), "name": name} for rid, name in cur.fetchall()]
    def get_animals_for_render(self, session_id: int):
        farm_id = self.get_farm_id_by_session(session_id)
        if not farm_id:
            return []
        cur = self.conn.cursor()
        cur.execute("""
            SELECT fr.x, fr.y, o.name, fr.object_id
              FROM farm_resources fr
              JOIN objects o ON o.object_id = fr.object_id
             WHERE fr.farm_id = :f
               AND fr.resource_kind = 'ANIMAL'
               AND fr.x IS NOT NULL AND fr.y IS NOT NULL
             ORDER BY fr.y, fr.x
        """, {"f": int(farm_id)})
        return [
            {"x": int(x), "y": int(y), "name": name, "object_id": int(oid)}
            for x, y, name, oid in cur.fetchall()
        ]
    def has_building(self, session_id: int, name_candidates: list[str]) -> bool:
        farm_id = self.get_farm_id_by_session(session_id)
        if not farm_id:
            return False
        cur = self.conn.cursor()
        cur.execute("""
            SELECT 1
              FROM farm_buildings b
              JOIN objects o ON o.object_id = b.object_id
             WHERE b.farm_id = :f
               AND (""" + " OR ".join([f"UPPER(o.name)=UPPER(:n{i})" for i in range(len(name_candidates))]) + """)
             FETCH FIRST 1 ROWS ONLY
        """, {"f": int(farm_id), **{f"n{i}": name_candidates[i] for i in range(len(name_candidates))}})
        return cur.fetchone() is not None
    def get_world_data(self, session_id: int) -> dict | None:
        try:
            farm_id = self.get_farm_id_by_session(session_id)
            if not farm_id:
                return None
            cur = self.conn.cursor()
            cur.execute("""
                SELECT s.current_day, f.energy, s.season_id, s.weather_id
                FROM sessions s
                JOIN farms f ON f.farm_id = s.farm_id
                WHERE s.session_id = :s
            """, {"s": session_id})
            session_status = cur.fetchone()
            if not session_status:
                return None
            cur.execute("""
                SELECT NVL(coins, 0)
                FROM farms
                WHERE farm_id = :f
            """, {"f": farm_id})
            coins_row = cur.fetchone()
            coins = float(coins_row[0]) if coins_row else 0
            farm_data = {
                "SESSION_ID": session_id,
                "farm_id": farm_id,
                "STATUS": {
                    "CURRENT_DAY": int(session_status[0]),
                    "ENERGY": int(session_status[1]),
                    "SEASON": session_status[2],
                    "WEATHER": session_status[3],
                    "MONEY": coins,
                },
                "TILES": [],
                "OBJECTS": self.get_objects_for_rendering(farm_id)
            }
            base_tiles_map = {}
            tiles_raw = self.get_map(farm_id)
            for t in (tiles_raw or []):
                if isinstance(t, dict):
                    tile = t
                elif isinstance(t, (list, tuple)) and len(t) >= 3:
                    tile = {"x": t[0], "y": t[1], "state": t[2]}
                else:
                    continue
                tile.update({
                    "OBJECT_ID": None,
                    "DAYS_OLD": 0,
                    "WATER_LEVEL": 0,
                })
                try:
                    key = (int(tile["x"]), int(tile["y"]))
                except Exception:
                    continue
                base_tiles_map[key] = tile
            resources = self.get_resources(farm_id)
            current_day = farm_data["STATUS"]["CURRENT_DAY"]
            for res in resources:
                if res.get("x") is not None and res.get("y") is not None:
                    key = (res["x"], res["y"])
                    if key in base_tiles_map:
                        base_tiles_map[key].update({
                            "OBJECT_ID": res["object_id"],
                            "DAYS_OLD": res.get("growth_stage", 0) if res["kind"] == "CROP" else 0,
                            "WATER_LEVEL": 1 if res.get("last_watered_day", 0) == current_day else 0
                        })
            farm_data["TILES"] = list(base_tiles_map.values())
            del farm_data["farm_id"]
            return farm_data
        except Exception as e:
            print(f"[DB ERROR get_world_data] {e}")
            return None
    def get_map(self, farm_id):
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT x, y, state
                FROM farm_tiles
                WHERE farm_id = :f
            """, {"f": farm_id})
            return [
                {"x": r[0], "y": r[1], "state": r[2]}
                for r in cur.fetchall()
            ]
        except Exception as e:
            print("[DB ERROR get_map]", e)
            return []
    def get_resources(self, farm_id):
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT resource_id, resource_kind, object_id,
                       quantity, x, y,
                       growth_stage,
                       last_watered_day,
                       is_fertilized,
                       has_drip_irrigation,
                       last_fed_day,
                       mood
                FROM farm_resources
                WHERE farm_id = :f
            """, {"f": farm_id})
            resources = []
            for r in cur.fetchall():
                resources.append({
                    "resource_id": r[0],
                    "kind": r[1],
                    "object_id": int(r[2]) if r[2] is not None else None,
                    "object_name": self.get_object_name_by_id(int(r[2])) if r[2] is not None else None,
                    "qty": r[3],
                    "x": r[4],
                    "y": r[5],
                    "growth_stage": r[6],
                    "last_watered_day": r[7],
                    "is_fertilized": r[8],
                    "has_drip": r[9],
                    "last_fed_day": r[10],
                    "mood": r[11],
                })
            return resources
        except Exception as e:
            print("[DB ERROR get_resources]", e)
            return []
    def get_orders(self, farm_id):
        try:
            cur = self.conn.cursor()
            try:
                cur.execute("""
                    SELECT order_id, object_id, required_qty,
                           reward_coins, deadline_day, status
                    FROM orders
                    WHERE farm_id = :f
                    ORDER BY deadline_day
                """, {"f": farm_id})
                rows = cur.fetchall()
                return [{
                    "order_id": r[0],
                    "object_id": r[1],
                    "qty": r[2],
                    "reward": r[3],
                    "deadline": r[4],
                    "status": r[5],
                } for r in rows]
            except Exception as e:
                if "ORA-00904" not in str(e):
                    raise
                cur.execute("""
                    SELECT order_id, object_id, required_qty,
                           reward_coins, deadline_day, is_completed
                    FROM orders
                    WHERE farm_id = :f
                    ORDER BY deadline_day
                """, {"f": farm_id})
                rows = cur.fetchall()
                return [{
                    "order_id": r[0],
                    "object_id": r[1],
                    "qty": r[2],
                    "reward": r[3],
                    "deadline": r[4],
                    "status": ("COMPLETED" if int(r[5] or 0) == 1 else "ACTIVE"),
                } for r in rows]
        except Exception as e:
            print("[DB ERROR get_orders]", e)
            return []
    def get_top_farmers(self, limit=10):
        try:
            cur = self.conn.cursor()
            cur.execute(f"""
                SELECT u.username, NVL(f.rating,0) AS rating
                FROM users u
                JOIN farms f ON f.user_id = u.user_id
                ORDER BY NVL(f.rating,0) DESC
                FETCH FIRST {int(limit)} ROWS ONLY
            """)
            return [{"username": r[0], "rating": r[1]} for r in cur.fetchall()]
        except Exception as e:
            print("[DB ERROR get_top_farmers]", e)
            return []
    def sleep_day(self, session_id):
        return self._call_func_varchar("farm_game.sleep_day", [session_id])
    def ensure_user_quests(self, user_id: int) -> str:
        try:
            _prev_ct = getattr(self.conn, "call_timeout", None)
            try:
                if _prev_ct is not None:
                    self.conn.call_timeout = 0
            except Exception:
                _prev_ct = None
            cur = self.conn.cursor()
            cur.callproc("farm_game.ensure_user_quests", [int(user_id)])
            try:
                self.conn.commit()
            except Exception:
                pass
            return "OK"
        except Exception as e:
            msg = str(e).splitlines()[0] if str(e) else "DB Error"
            print("[DB ERROR ensure_user_quests]", msg)
            return msg
    def get_user_quests(self, user_id: int):
        user_id = int(user_id)
        cur = None
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT
                  uq.user_quest_id,
                  uq.quest_id,
                  q.description,
                  q.target_amount,
                  q.reward_coins,
                  uq.progress,
                  uq.status
                FROM user_quests uq
                JOIN quests q ON q.quest_id = uq.quest_id
                WHERE uq.user_id = :1
                ORDER BY uq.quest_id
            """, [user_id])
            cols = [d[0].lower() for d in cur.description]
            rows = cur.fetchall()
            print(f"[QUESTS] loaded {len(rows)} quests")
            quests = []
            for r in rows:
                q = dict(zip(cols, r))
                q = {str(k).lower(): v for k, v in q.items()}
                q["status"] = (q.get("status") or "ACTIVE").upper()
                q["progress"] = int(q.get("progress") or 0)
                q["target_amount"] = int(q.get("target_amount") or 0)
                q["reward_coins"] = int(q.get("reward_coins") or 0)
                quests.append(q)
            return quests
        except Exception as e:
            print("[DB ERROR get_user_quests]", e)
            return []
        finally:
            if cur:
                cur.close()
    def get_quests(self, user_id: int):
        return self.get_user_quests(int(user_id))
    def progress_quest(self, user_id: int, event: str):
        try:
            cur = self.conn.cursor()
            cur.callproc("farm_game.progress_quest", [int(user_id), str(event)])
            try:
                self.conn.commit()
            except Exception:
                pass
            return "OK"
        except Exception as e:
            msg = str(e).splitlines()[0] if str(e) else "DB Error"
            print("[DB ERROR progress_quest]", msg)
            return msg
    def claim_quest_reward(self, user_id: int, user_quest_id: int):
        try:
            msg = self._call_func_varchar("farm_game.claim_quest_reward", [int(user_id), int(user_quest_id)])
            try:
                self.conn.commit()
            except Exception:
                pass
            return msg or "Награда получена!"
        except Exception as e:
            print("[DB ERROR claim_quest_reward pkg]", str(e).splitlines()[0] if str(e) else "DB Error")
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT NVL(q.reward_coins, 0) AS reward
                  FROM user_quests uq
                  JOIN quests q ON q.quest_id = uq.quest_id
                 WHERE uq.user_quest_id = :uqid
                   AND uq.user_id = :uid
            """, {"uqid": int(user_quest_id), "uid": int(user_id)})
            row = cur.fetchone()
            reward = int(row[0]) if row and row[0] is not None else 0
            cur.execute("""
                UPDATE user_quests
                   SET status = 'CLAIMED'
                 WHERE user_quest_id = :uqid
                   AND user_id = :uid
            """, {"uqid": int(user_quest_id), "uid": int(user_id)})
            if reward > 0:
                try:
                    cur.execute("""
                        UPDATE users
                           SET money = NVL(money, 0) + :r
                         WHERE user_id = :uid
                    """, {"r": int(reward), "uid": int(user_id)})
                except Exception:
                    pass
            self.conn.commit()
            return f"+{reward} монет!" if reward > 0 else "Награда получена!"
        except Exception as e2:
            msg2 = str(e2).splitlines()[0] if str(e2) else "DB Error"
            print("[DB ERROR claim_quest_reward fallback]", msg2)
            return "Ошибка при получении награды."
    def get_object_id(self, name_or_id):
        if name_or_id is None:
            return None
        if isinstance(name_or_id, int):
            return int(name_or_id)
        s = str(name_or_id).strip()
        if s.isdigit():
            return int(s)
        if not hasattr(self, "_object_id_cache"):
            self._object_id_cache = {}
        key = s.upper()
        if key in self._object_id_cache:
            return self._object_id_cache[key]
        try:
            cur = self.conn.cursor()
            cur.execute("""
                SELECT object_id
                FROM objects
                WHERE UPPER(name) = :n
                FETCH FIRST 1 ROWS ONLY
            """, {"n": key})
            row = cur.fetchone()
            oid = int(row[0]) if row else None
            self._object_id_cache[key] = oid
            return oid
        except Exception as e:
            print("[DB ERROR get_object_id]", e)
            return None
    def get_object_id_any(self, candidates):
        for c in candidates:
            oid = self.get_object_id(c)
            if oid:
                return oid
        return None
    def buy_animal(self, session_id, animal_name_or_id, x=None, y=None):
        oid = self.get_object_id(animal_name_or_id)
        if not oid:
            return f"Не найден object_id для животного: {animal_name_or_id}"
        if x is None or y is None:
            x, y = 8, 16
        try:
            return self._call_func_varchar("farm_game.buy_animal", [session_id, oid, int(x), int(y)])
        except Exception as e:
            try:
                return self._call_func_varchar("farm_game.buy_animal", [session_id, oid])
            except Exception as e2:
                print("[DB ERROR buy_animal]", e, e2)
                return f"Ошибка покупки животного: {str(e2).splitlines()[0] if str(e2) else 'DB error'}"
    def place_animal(self, session_id: int, animal_object_id: int, x: int, y: int) -> str:
        return self._call_func_varchar(
            "farm_game.buy_animal",
            [int(session_id), int(animal_object_id), int(x), int(y)]
        )
    def place_building(self, session_id: int, building_object_id: int, x: int, y: int) -> str:
        return self._call_func_varchar(
            "farm_game.build_structure",
            [int(session_id), int(building_object_id), int(x), int(y)]
        )
    def get_object_name(self, object_id: int) -> str:
        try:
            cur = self.conn.cursor()
            cur.execute("SELECT name FROM objects WHERE object_id = :id", {"id": int(object_id)})
            row = cur.fetchone()
            return row[0] if row else ""
        except Exception:
            return ""
    def has_building_with_keywords(self, session_id: int, keywords) -> bool:
        try:
            farm_id = self.get_farm_id_by_session(session_id)
            if not farm_id:
                return False
            cur = self.conn.cursor()
            cur.execute("""
                SELECT o.name
                  FROM farm_buildings b
                  JOIN objects o ON o.object_id = b.object_id
                 WHERE b.farm_id = :f
            """, {"f": int(farm_id)})
            names = [str(r[0]).lower() for r in cur.fetchall() if r and r[0]]
            kw = [str(k).lower() for k in keywords]
            return any(any(k in n for k in kw) for n in names)
        except Exception:
            return False
    def has_building_object(self, session_id: int, building_object_id: int) -> bool:
        """
        Проверяем, что на ферме есть здание с заданным object_id.
        Сейчас здания хранятся в farm_buildings, поэтому смотрим туда.
        """
        farm_id = self.get_farm_id_by_session(session_id)
        if not farm_id:
            return False
        cur = self.conn.cursor()
        cur.execute("""
            SELECT 1
              FROM farm_buildings
             WHERE farm_id = :f
               AND object_id = :oid
             FETCH FIRST 1 ROWS ONLY
        """, {"f": int(farm_id), "oid": int(building_object_id)})
        return cur.fetchone() is not None
    def has_materials(self, session_id, requirements: dict) -> bool:
        farm_id = self.get_farm_id_by_session(session_id)
        if not farm_id:
            return False
        cur = self.conn.cursor()
        for name, qty in requirements.items():
            oid = self.get_object_id_any([name, name.upper()])
            if not oid:
                return False
            cur.execute("""
                SELECT NVL(SUM(quantity),0)
                FROM farm_resources
                WHERE farm_id = :f
                  AND object_id = :o
                  AND resource_kind IN ('INVENTORY','STORAGE')
            """, {"f": farm_id, "o": oid})
            if cur.fetchone()[0] < qty:
                return False
        return True
    def consume_materials(self, session_id, requirements: dict):
        farm_id = self.get_farm_id_by_session(session_id)
        cur = self.conn.cursor()
        for name, qty in requirements.items():
            oid = self.get_object_id_any([name, name.upper()])
            cur.execute("""
                UPDATE farm_resources
                SET quantity = quantity - :q
                WHERE farm_id = :f
                  AND object_id = :o
                  AND resource_kind IN ('INVENTORY','STORAGE')
                  AND quantity >= :q
            """, {"q": qty, "f": farm_id, "o": oid})
        self.conn.commit()
    def get_inventory_dict(self, session_id: int) -> dict:
        farm_id = self.get_farm_id_by_session(session_id)
        cur = self.conn.cursor()
        cur.execute("""
            SELECT o.name, SUM(fr.quantity)
            FROM farm_resources fr
            JOIN objects o ON o.object_id = fr.object_id
            WHERE fr.farm_id = :f
              AND fr.resource_kind IN ('INVENTORY','STORAGE')
            GROUP BY o.name
        """, {"f": farm_id})
        return {name.upper(): int(qty or 0) for name, qty in cur.fetchall()}
class AsyncDB:
    def __init__(self, make_db):
        self._make_db = make_db
        self._in = queue.Queue()
        self._out = queue.Queue()
        self._stop = False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
    def _run(self):
        db = self._make_db()
        while not self._stop:
            try:
                fn, cb_ok, cb_err = self._in.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                res = fn(db)
                self._out.put((cb_ok, res, None))
            except Exception as e:
                self._out.put((cb_err, None, e))
    def call(self, fn, on_ok=None, on_err=None):
        self._in.put((fn, on_ok, on_err))
    def pump(self, max_cb=5):
        n = 0
        while n < max_cb:
            try:
                cb, res, err = self._out.get_nowait()
            except queue.Empty:
                break
            if cb:
                try:
                    cb(res if err is None else err)
                except Exception:
                    traceback.print_exc()
            n += 1
def make_db():
    return Database()