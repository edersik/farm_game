import pygame
import os
import time
from collections import deque
import re
import threading
from db import Database
from interface import Interface
from db import AsyncDB, make_db
UPGRADE_REQUIREMENTS = {
    "HOUSE": {
        1: {"boards": 15, "nails": 3},
    },
    "STORAGE": {
        1: {"boards": 10, "nails": 5},
    },
    "WELL": {
        1: {"boards": 5, "nails": 2},
    },
}
SCREEN_W, SCREEN_H = 1280, 720
TILE_SIZE = 32
WORLD_SIZE = (40, 25)
TILE_LABELS_RU = {
    "EMPTY":   "Пусто",
    "PLOWED":  "Вспах.",
    "WATERED": "Полито",
    "OCCUPIED": "Посаж."
}
CROP_KEYWORDS = {
    "carrot": ["морковь"],
    "potato": ["картофель"],
    "wheat":  ["пшеница"],
}
SPRITE_DEFS = {
    "tiles": {
        "EMPTY":        (0,   0, 32, 32),
        "PLOWED":       (32,  0, 32, 32),
        "WATERED":      (64,  0, 32, 32),
        "OCCUPIED":     (0,   0, 32, 32),
        "OCCUPIED_PART": (0, 0, 32, 32)
    },
    "objects": {
        "HOUSE_LVL1": (0, 64, 96, 96),
        "BARN_LVL1":  (96, 64, 64, 64),
        "WELL_LVL1":  (160, 64, 32, 32)
    },
    "player": {
        "DOWN":     (0,   0, 32, 32)
    }
}
class SpriteAtlas:
    def __init__(self, base_path):
        self.base_path = base_path
        self.cache = {}

    def load_image(self, filename):
        # Cache-aware image loader. Returns None if file is missing/corrupt.
        if filename in self.cache:
            return self.cache[filename]
        path = os.path.join(self.base_path, filename)
        if not os.path.exists(path):
            self.cache[filename] = None
            return None
        try:
            img = pygame.image.load(path).convert_alpha()
        except Exception:
            self.cache[filename] = None
            return None
        self.cache[filename] = img
        return img

    def get_region(self, filename, rect):
        # rect: (x, y, w, h)
        full_image = self.get_full_sprite(filename)
        if full_image is None:
            return pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
        return full_image.subsurface(rect)

    def get_full_sprite(self, filename):
        if filename not in self.cache:
            self.cache[filename] = self.load_image(filename)
        return self.cache[filename]
    
    def load_animal(self, object_name: str):
        if not object_name:
            return None
        name = str(object_name).lower()
        try:
            if "курица" in name or "chicken" in name or "hen" in name:
                return self.get_full_sprite("animals/chicken.png")
            if "корова" in name or "cow" in name:
                return self.get_full_sprite("animals/cow.png")
        except Exception:
            return None
        return None
    
    def load_crop(self, object_name: str, stage: int):
        """
        Возвращает спрайт культуры по имени объекта и стадии роста (0..4).
        Ожидаемые файлы:
          sprites/crops/carrot_0.png ... carrot_4.png
          sprites/crops/potato_0.png ... potato_4.png
          sprites/crops/wheat_0.png  ... wheat_4.png
        """
        if not object_name:
            return None

        name = str(object_name).lower().strip()

        # Определяем тип культуры по ключевым словам (рус/англ)
        crop_key = None
        if ("морков" in name) or ("carrot" in name):
            crop_key = "carrot"
        elif ("картоф" in name) or ("potato" in name):
            crop_key = "potato"
        elif ("пшениц" in name) or ("wheat" in name):
            crop_key = "wheat"
        else:
            return None

        try:
            st = int(stage)
        except Exception:
            st = 0
        st = max(0, min(4, st))

        # Грузим отдельным файлом
        filename = os.path.join("crops", f"{crop_key}_{st}.png")
        try:
            return self.get_full_sprite(filename)
        except Exception:
            return None


class Tile:
    def __init__(self, x, y, state="EMPTY", object_id=None, days_old=0, water_level=0):
        self.x = x
        self.y = y
        self.state = state
        self.object_id = object_id
        self.days_old = days_old
        self.water_level = water_level
        self.sprite = None
        import random
        self.variant = random.randint(0, 3)
    def update_sprite(self, atlas):
        state = getattr(self, "state", "EMPTY") or "EMPTY"
        self.state = state
        sprite_key = state
        if sprite_key in SPRITE_DEFS["tiles"]:
            rect = SPRITE_DEFS["tiles"][sprite_key]
            if self.state == "EMPTY":
                img = atlas.load_image(f"tiles/empty_{self.variant}.png")
                if img is not None:
                    self.sprite = img
                else:
                    self.sprite = atlas.get_region("tiles.png", rect)
            elif self.state == "PLOWED":
                img = atlas.load_image(f"tiles/plowed_{self.variant}.png")
                if img is not None:
                    self.sprite = img
                else:
                    self.sprite = atlas.get_region("tiles.png", rect)
            elif self.state == "WATERED":
                img = atlas.load_image(f"tiles/watered_{self.variant}.png")
                if img is not None:
                    self.sprite = img
                else:
                    self.sprite = atlas.get_region("tiles.png", rect)
            else:
                img = atlas.load_image(f"tiles/plowed_{self.variant}.png")
                if img is not None:
                    self.sprite = img
                else:
                    self.sprite = atlas.get_region("tiles.png", rect)
        else:
            img = atlas.load_image(f"tiles/plowed_{self.variant}.png")
            if img is not None:
                self.sprite = img
            else:
                self.sprite = atlas.get_region("tiles.png", SPRITE_DEFS["tiles"]["EMPTY"])
class GameObject:
    def __init__(self, x, y, object_name, atlas, w_tiles=1, h_tiles=1, level=1):
        self.x = x
        self.y = y
        self.object_name = object_name
        self.atlas = atlas
        self.width_tiles = w_tiles
        self.height_tiles = h_tiles
        self.level = level
        self.sprite = None
        self._load_sprite()
    def _load_sprite(self):
        name = str(self.object_name)
        filename = None
        if "Дом" in name:
            lvl = 1
            m = re.search(r"ур\.(\d+)", name)
            if m:
                lvl = int(m.group(1))
            filename = f"house_lvl{lvl}.png"
        elif "Сарай" in name:
            filename = "barn_lvl1.png"
        elif "Курятник" in name:
            filename = "chicken_coop.png"
        elif "Коровник" in name:
            filename = "cow_shed.png"
        elif "Силос" in name:
            filename = "silo.png"
        elif "Колодец" in name:
            filename = "well_lvl1.png"
        if not filename:
            safe = (
                name.lower()
                .replace(" ", "_")
                .replace("(", "")
                .replace(")", "")
                .replace(".", "")
            )
            filename = f"{safe}.png"
        img = self.atlas.get_full_sprite(filename)
        if img:
            rect = img.get_bounding_rect()
            img = img.subsurface(rect).copy()
            self.sprite = img
        TILE = 32
        if self.sprite:
            target_w = self.width_tiles * TILE
            scale = target_w / self.sprite.get_width()
            target_h = int(self.sprite.get_height() * scale)
            self.sprite = pygame.transform.scale(self.sprite, (target_w, target_h))
        name_l = name.lower()
        if "коровник" in name_l:
            if self.width_tiles < 3 or self.height_tiles < 2:
                self.width_tiles, self.height_tiles = 3, 2
        elif "курятник" in name_l:
            if self.width_tiles < 2 or self.height_tiles < 2:
                self.width_tiles, self.height_tiles = 2, 2
        elif "дом" in name_l:
            if self.width_tiles < 3 or self.height_tiles < 3:
                self.width_tiles, self.height_tiles = 3, 3
        elif "сарай" in name_l:
            if self.width_tiles < 2 or self.height_tiles < 2:
                self.width_tiles, self.height_tiles = 2, 2
    def draw(self, screen, tile_size=32):
        if not self.sprite:
            return
        base_x = (self.x - 1) * tile_size
        base_y = (self.y - 1) * tile_size
        foot_h = self.height_tiles * tile_size
        spr_w = self.sprite.get_width()
        spr_h = self.sprite.get_height()
        draw_x = base_x
        draw_y = base_y + foot_h - spr_h
        screen.blit(self.sprite, (draw_x, draw_y))
class Player:
    def __init__(self, x, y, atlas):
        self.x = x * TILE_SIZE
        self.y = y * TILE_SIZE
        self.speed = 200
        rect = SPRITE_DEFS["player"]["DOWN"]
        self.sprite = atlas.get_region("player.png", rect)
        self.atlas = atlas
    def draw(self, screen):
        screen.blit(self.sprite, (screen.get_width() // 2 - TILE_SIZE // 2, screen.get_height() // 2 - TILE_SIZE // 2))
class Game:
    def __init__(self, screen, username, db):
        self.screen = screen
        self.session_id = None
        self.username = username
        self.db = db
        self.async_db = AsyncDB(make_db)
        self.atlas = SpriteAtlas("sprites")
        self._watered_overlay = None
        try:
            path = os.path.join('sprites','ui','watered_overlay.png')
            if os.path.exists(path):
                self._watered_overlay = pygame.image.load(path).convert_alpha()
        except Exception:
            self._watered_overlay = None
        self.current_tool = "PLOW"
        self.tool_map = {"PLOW": "Motyga", "SEED": "Semena", "WATER": "Leika", "HARVEST": "Sbor", "NONE": "None"}
        self.selected_seed = None
        self.selected_seed_index = 0
        self.interface = Interface(self.screen, self.set_current_tool)
        self.interface.setup_ui()
        self.interface.on_open_shop = self.refresh_shop_async
        self._ui_queue = deque()
        self._last_shop_visible = False
        self._shop_loading = False
        self._shop_loaded = False
        self._craft_loaded = False
        self._craft_loading = False
        self.interface.on_open_quests = self.refresh_quests
        self.interface.panels["craft"].on_craft = self.craft_item
        self.interface.on_quit = lambda: setattr(self, "running", False)
        self.interface.panels["shop"].on_buy = self.handle_shop_buy
        self.interface.panels["shop"].on_sell_all = self.handle_shop_sell_all
        qp = self.interface.panels.get("quests")
        if qp:
            qp.on_claim = self.claim_quest

        self.tiles = {}
        self.objects = []
        self.crops = {}
        self.animals = []
        self.player = Player(WORLD_SIZE[0] // 2, WORLD_SIZE[1] // 2, self.atlas)
        self.tick_timer = 0.0
        self.world_refresh_timer = 0.0
        self.WORLD_REFRESH_INTERVAL = 999999.0
        self.STATUS_REFRESH_INTERVAL = 4.0
        self.clock = pygame.time.Clock()
        self.FPS = 60
        self.running = True
        self.day = 1
        self.money = 0
        self.energy = 100
        self.season = "Vesna"
        self.weather = "Solnechno"
        self.status_refresh_timer = 0.0
        self._last_status_day = None
        self._last_weather_id = None
        self._last_weather_name = None
        self._rain_applied_day = None
        pygame.font.init()
        self.font = pygame.font.Font(None, 18)
        self.last_input_time = pygame.time.get_ticks()
        self.IDLE_LIMIT_MS = 5 * 60 * 1000
        self.need_reload_world = False
        self.need_refresh_seed_inventory = False
        self._seed_inv_refresh_at = 0
        self.SOFT_RELOAD_DELAY = 0.25
        self.soft_reload_pending = False
        self.soft_reload_timer = 0.0
        self.show_loading_on_reload = False
        self._last_quests_refresh = 0
        self.inventory = {}
    def _pump_loading(self, text="Загрузка..."):
        for _ in pygame.event.get():
            pass
        self.screen.fill((10, 10, 10))
        font = pygame.font.Font(None, 36)
        surf = font.render(text, True, (240, 240, 240))
        self.screen.blit(surf, (self.screen.get_width()//2 - surf.get_width()//2,
                               self.screen.get_height()//2 - surf.get_height()//2))
        pygame.display.flip()
    def _humanize_oracle_msg(self, msg):
        if not msg:
            return ""
        msg = str(msg).strip()
        if msg == "OK":
            return ""
        if msg == "INSUFFICIENT_MONEY":
            return "Недостаточно монет"
        if msg == "INSUFFICIENT_INVENTORY":
            return "Недостаточно в инвентаре"
        if msg == "INVALID_ACTION":
            return "Невозможно выполнить"
        if msg == "MAX_LEVEL_REACHED":
            return "Максимальный уровень"
        if msg == "COOLDOWN_ACTIVE":
            return "Подождите немного"
        if msg == "INVALID_TARGET":
            return "Неверная цель"
        if msg == "NO_PRODUCT_AVAILABLE":
            return "Нечего собирать"
        if msg == "ANIMAL_FED_RECENTLY":
            return "Животное недавно кормили"
        if msg == "ANIMAL_NOT_FOUND":
            return "Животное обновилось. Кликни ещё раз."
        return msg
    def upgrade_building_safe(self, building):
        lvl = building["lvl"]
        name = building["name"].upper()
        if lvl >= 2:
            self.interface.show_message("Максимальный уровень")
            return
        inventory = self.db.get_inventory_dict(self.session_id)
        def has(req):
            return all(inventory.get(k, 0) >= v for k, v in req.items())
        def consume(req):
            for mat, qty in req.items():
                oid = self.db.get_object_id_any([mat])
                self.db._call_func_varchar(
                    "farm_game.consume_item",
                    [self.session_id, oid, qty]
                )
        if "HOUSE" in name:
            req = {"BOARD": 15, "NAIL": 3}
            if not has(req):
                self.interface.show_message("Нужно: 15 досок, 3 гвоздя")
                return
            consume(req)
            self.db.upgrade_house(self.session_id)
        elif "STORAGE" in name:
            req = {"BOARD": 10, "NAIL": 5}
            if not has(req):
                self.interface.show_message("Нужно: 10 досок, 5 гвоздей")
                return
            consume(req)
            self.db.upgrade_building(self.session_id, building["object_id"])
        elif "WELL" in name:
            req = {"BOARD": 5, "NAIL": 2}
            if not has(req):
                self.interface.show_message("Нужно: 5 досок, 2 гвоздя")
                return
            consume(req)
            self.db.upgrade_building(self.session_id, building["object_id"])
        else:
            return
        self.reload_world()
        self.interface.show_message("Здание улучшено!")
    def start_game_session(self, user_id):
        print(f"[DEBUG] 1. Starting session for user {user_id}...")
        self.user_id = user_id
        self._pump_loading("Создание сессии...")
        world_data = self.db.start_session_safe(user_id)
        print(f"[DEBUG] 2. DB returned  {bool(world_data)}")
        if world_data:
            self.session_id = world_data.get('SESSION_ID')
            if not self.session_id:
                print("[Game ERROR] Session ID is missing in world_data.")
                self.running = False
                return
            self.need_refresh_seed_inventory = True
            print("[DEBUG] 3. Inventory loaded.")
            self.interface.load_quests([])
            self._pump_loading("Загрузка мира...")
            self.reload_world(world_data)
            print(f"[Game] Session started: ID={self.session_id}. Ready for main loop.")
            self.interface.panels["craft"].load_recipes(self.db.get_recipes())
            self.interface.on_sleep = lambda: self.handle_sleep()
            if "shop" in self.interface.panels and hasattr(self.interface.panels["shop"], "set_callbacks"):
                self.interface.panels["shop"].set_callbacks(
                    on_buy=self.handle_shop_buy,
                    on_sell_all=self.handle_shop_sell_all
                )

            # NEW: гарантируем наличие квестов для пользователя и сразу загружаем их в UI
            self.async_db.call(
                lambda db: db.ensure_user_quests(self.user_id),
                on_ok=lambda _res: self.refresh_quests()
            )
        else:
            print("[Game ERROR] Failed to start game session. Exiting.")
            self.running = False
    def close_session(self):
        if self.session_id:
            print(f"[Game] Leaving session ACTIVE: ID={self.session_id}")
        self.session_id = None
    def _enqueue_ui(self, fn):
        try:
            self._ui_queue.append(fn)
        except Exception:
            try:
                fn()
            except Exception:
                pass
    def reload_world(self, session_data=None):
        if not session_data and self.session_id:
            session_data = self.db.get_world_data(self.session_id)
        if not session_data:
            print("[Game ERROR] Failed to reload world data.")
            return
        new_tiles = {}
        for tile_data in session_data.get('TILES', []):
            try:
                x = int(tile_data['x'])
                y = int(tile_data['y'])
            except (KeyError, ValueError):
                continue
            state = tile_data['state']
            object_id = tile_data.get('OBJECT_ID')
            tile = Tile(x, y, state, object_id)
            tile.update_sprite(self.atlas)
            new_tiles[(x, y)] = tile
        self.tiles = new_tiles
        self.objects = []
        for b in self.db.get_buildings_for_render(self.session_id):
            obj = GameObject(
                int(b["x"]), int(b["y"]),
                b["name"],
                self.atlas,
                w_tiles=b["w"],
                h_tiles=b["h"],
                level=b["lvl"],
            )
            self.objects.append(obj)
        self.crops = {}
        for c in self.db.get_crops_for_render(self.session_id):
            self.crops[(int(c["x"]), int(c["y"]))] = c
        for (x, y), c in self.crops.items():
            t = self.tiles.get((x, y))
            c["watered_today"] = (t is not None and t.state == "WATERED")
        self.animals = []
        for a in self.db.get_animals_for_render(self.session_id):
            name = a.get("name") or ""
            sprite = self.atlas.load_animal(name)
            self.animals.append({
                "x": int(a["x"]),
                "y": int(a["y"]),
                "name": name,
                "object_id": int(a["object_id"]),
                "sprite": sprite
            })
        status = session_data.get('STATUS', {})
        self.day = status.get('CURRENT_DAY', 1)
        self.money = status.get('MONEY', 0)
        self.energy = status.get('ENERGY', 100)
        self.season = status.get('SEASON', "Vesna")
        self.weather = status.get('WEATHER', "Solnechno")
        self.interface.update_data(
            day=self.day,
            money=self.money,
            energy=self.energy,
            season=self.season,
            weather=self.weather
        )
    def _refresh_single_tile(self, tx, ty):
        if not self.session_id:
            return
        td = self.db.get_tile_data(self.session_id, tx, ty)
        if not td:
            return
        t = self.tiles.get((tx, ty))
        if t is None:
            t = Tile(int(tx), int(ty), "EMPTY", None)
        t.state = td.get("state") or "EMPTY"
        t.object_id = td.get("object_id")
        t.update_sprite(self.atlas)
        self.tiles[(tx, ty)] = t
        if td.get("kind") == "CROP" and td.get("object_id") is not None:
            self.crops[(int(tx), int(ty))] = {
                "x": int(tx),
                "y": int(ty),
                "stage": td.get("stage", 0),
                "name": td.get("name")
            }
        else:
            self.crops.pop((int(tx), int(ty)), None)
        st = self.db.get_status_light(self.session_id)
        if st:
            self.day = st.get("CURRENT_DAY", self.day)
            self.energy = st.get("ENERGY", self.energy)
            self.money = st.get("MONEY", self.money)
            self.season = st.get("SEASON", self.season)
            self.weather = st.get("WEATHER", self.weather)
            self.interface.update_data(
                day=self.day,
                money=self.money,
                energy=self.energy,
                season=self.season,
                weather=self.weather
            )
    def set_current_tool(self, tool_name):
        self.current_tool = tool_name
        if hasattr(self.interface, "set_tool_visual"):
            self.interface.set_tool_visual(tool_name)
        self.interface.update_data(
            getattr(self.interface, "day", 1),
            getattr(self.interface, "money", 0),
            getattr(self.interface, "energy", 100),
            tool_name,
            getattr(self.interface, "season", "Vesna"),
            getattr(self.interface, "weather", "Solnechno"),
        )
    def screen_to_tile(self, px, py):
        world_x = px + self.player.x - self.screen.get_width() // 2
        world_y = py + self.player.y - self.screen.get_height() // 2
        tx = world_x // TILE_SIZE + 1
        ty = world_y // TILE_SIZE + 1
        return int(tx), int(ty)
    def building_at_tile(self, tx, ty):
        for b in self.objects:
            if b.x <= tx < b.x + b.width_tiles and b.y <= ty < b.y + b.height_tiles:
                return b
        return None
    def open_building(self, building):
        n = (building.object_name or "").lower()
        if ("дом" in n) or ("house" in n) or ("home" in n):
            self.interface.open_panel("craft")
            if not self._craft_loaded:
                self.refresh_craft_async()
            return
        if ("сарай" in n) or ("barn" in n) or ("storage" in n) or ("warehouse" in n):
            items = self.db.get_storage_items(self.session_id)
            self.interface.panels["storage"].load_items(items)
            self.interface.open_panel("storage")
            return
        if ("колод" in n) or ("well" in n):
            self.interface.toast("Набрал воды", 1.5)
            return
        self.interface.toast(f"Открываю: {building.object_name}", 1.5)
    def buy_animal(self, animal_id, x, y):
        res = self.db.buy_animal(self.session_id, animal_id, x, y)
        if res == "OK" or "успеш" in str(res).lower():
            self.db.progress_quest(self.user_id, "BUY_ANIMAL")
        return res
    def craft_item(self, recipe_id):
        if not self.session_id:
            return
        rid = int(recipe_id)
        self.interface.toast("Крафт...")
        def worker():
            t0 = time.perf_counter()
            try:
                msg = self.db.craft_item(self.session_id, rid)
                def apply():
                    self.interface.toast(msg)
                    self.need_reload_world = True
                    self.need_refresh_seed_inventory = True
                    self.refresh_quests()
                    self.refresh_money()
                    if msg == "OK":
                        self.db.progress_quest(self.user_id, "CRAFT")
                self._enqueue_ui(apply)
            except Exception as e:
                self._enqueue_ui(lambda: self.interface.toast(f"Ошибка крафта: {e}"))
            finally:
                dt = (time.perf_counter() - t0) * 1000.0
                if dt > 250:
                    print(f"[PERF] craft_item took {dt:.0f} ms")
        threading.Thread(target=worker, daemon=True).start()
    def handle_world_click(self, tile_x, tile_y, mouse_button):
        for a in getattr(self, "animals", []) or []:
            if int(a["x"]) == int(tile_x) and int(a["y"]) == int(tile_y):
                if mouse_button == 1:
                    def _ok(msg):
                        if msg == "ANIMAL_NOT_FOUND":
                            self.interface.toast("Животное обновилось. Кликни ещё раз.", 2.5)
                            self.need_reload_world = True
                            self.show_loading_on_reload = True
                            return
                        txt = self._humanize_oracle_msg(msg)
                        if txt:
                            self.interface.toast(txt, 2.8)
                        self.need_reload_world = True
                        self.need_refresh_seed_inventory = True
                    self.async_db.call(
                        lambda db: db.feed_animal(self.session_id, int(tile_x), int(tile_y)),
                        on_ok=_ok,
                    )
                    return True
                if mouse_button == 3:
                    def _ok(msg):
                        if msg == "ANIMAL_NOT_FOUND":
                            self.interface.toast("Животное обновилось. Кликни ещё раз.", 2.5)
                            self.need_reload_world = True
                            self.show_loading_on_reload = True
                            return
                        txt = self._humanize_oracle_msg(msg)
                        if msg == "OK" or txt == "":
                            self.interface.toast("Продукция собрана и отправлена в склад", 3.0)
                        else:
                            self.interface.toast(txt, 2.8)
                        self.need_reload_world = True
                        self.need_refresh_seed_inventory = True
                        self.refresh_money()
                        try:
                            storage = self.interface.panels.get("storage")
                            if storage and getattr(storage, "visible", False):
                                items = self.db.get_storage_items(self.session_id)
                                storage.load_items(items)
                        except Exception:
                            pass
                    self.async_db.call(
                        lambda db: db.collect_animal_product(self.session_id, int(tile_x), int(tile_y)),
                        on_ok=_ok,
                    )
                    return True
                return True
        return False
    def _place_pending_at(self, tx, ty):
        pending = getattr(self, "_pending_place", None)
        if not pending:
            return
        kind = pending["kind"]
        object_id = pending["object_id"]
        qty = pending["qty"]
        def _ok(msg):
            txt = self._humanize_oracle_msg(msg)
            if txt:
                self.interface.toast(txt, 2.8)
            self.need_reload_world = True
            self.need_refresh_seed_inventory = True
            self.refresh_money()
            self._pending_place = None
            if kind == "ANIMAL" and (msg == "OK" or "успеш" in str(msg).lower()):
                self.db.progress_quest(self.user_id, "BUY_ANIMAL")
            if kind == "BUILDING" and msg == "OK":
                self.db.progress_quest(self.user_id, "BUILD")
        def _err(e):
            print(f"[PLACE {kind} ERROR]", e)
            self.interface.toast(f"Ошибка размещения ({kind}). См. консоль.", 3.0)
            self._pending_place = None
        if kind == "BUILDING":
            self.async_db.call(
                lambda db: (
                    db.place_building(self.session_id, object_id, tx, ty),
                    self.db.progress_quest(self.user_id, "BUILD")
                )[0],
                on_ok=_ok,
                on_err=_err
            )
        elif kind == "ANIMAL":
            animal_name = ""
            try:
                animal_name = self.db.get_object_name(int(object_id))
            except Exception:
                animal_name = ""
            name_l = animal_name.lower()
            if "chicken" in name_l or "hen" in name_l or "курица" in name_l:
                if getattr(self, "coop_object_id", None) is not None:
                    if not self.db.has_building_object(self.session_id, self.coop_object_id):
                        self.interface.toast("Сначала построй курятник, потом покупай курицу.", 3.0)
                        self._pending_place = None
                        return
                else:
                    if not self.db.has_building_with_keywords(self.session_id, ["coop", "hen", "chicken", "курятник"]):
                        self.interface.toast("Сначала построй курятник, потом покупай курицу.", 3.0)
                        self._pending_place = None
                        return
            if "cow" in name_l or "корова" in name_l:
                if not self.db.has_building_with_keywords(self.session_id, ["barn", "cow", "коровник", "сарай"]):
                    self.interface.toast("Сначала построй коровник, потом покупай корову.", 3.0)
                    self._pending_place = None
                    return
            self.async_db.call(
                lambda db: (
                    db.place_animal(self.session_id, object_id, tx, ty),
                    self.db.progress_quest(self.user_id, "BUY_ANIMAL")
                )[0],
                on_ok=_ok,
                on_err=_err
            )
        else:
            self.interface.toast("Неизвестный тип объекта для размещения.", 2.5)
            self._pending_place = None
    def handle_sleep(self):
        if not self.session_id:
            return
        def _ok(msg):
            self.interface.toast(msg)
            self.need_refresh_seed_inventory = True
            self.need_reload_world = True
            self.show_loading_on_reload = True
            self.refresh_quests()
            self.refresh_money()
            self.db.progress_quest(self.user_id, "SLEEP")
        self.async_db.call(
            lambda db: (
                db.sleep_day(self.session_id),
                self.db.progress_quest(self.user_id, "SLEEP")
            )[0],
            on_ok=_ok
        )
    def apply_action(self, tx, ty):
        if not self.session_id: return
        mode = getattr(self, "tool_mode", None)
        if mode is None:
            return
        if mode == 0:
            return
        if self.building_at_tile(tx, ty):
            self.interface.toast("Здесь находится постройка")
            return
        if mode == 1:
            def _ok(result):
                self.interface.toast(result)
                self._refresh_single_tile(tx, ty)
                if result and "ошиб" not in result.lower() and "нельзя" not in result.lower():
                    self.refresh_quests()
            self.async_db.call(
                lambda db: db.plow(self.session_id, tx, ty),
                on_ok=_ok
            )
        elif mode == 2:
            seeds = getattr(self.interface, "seed_inventory", None) or []
            if not self.selected_seed:
                self._cycle_seed(0)
            def _ok(result):
                self.interface.toast(result)
                self._refresh_single_tile(tx, ty)
                self.need_refresh_seed_inventory = True
                if result and "ошиб" not in result.lower() and "нельзя" not in result.lower():
                    self.refresh_quests()
            self.async_db.call(
                lambda db: db.plant(self.session_id, self.selected_seed["object_id"], tx, ty),
                on_ok=_ok
            )
        elif mode == 3:
            tile = self.tiles.get((tx, ty))
            if getattr(tile, "state", "EMPTY") not in ("OCCUPIED", "WATERED"):
                self.interface.toast("Нечего поливать")
                return
            def _ok(result):
                self.interface.toast(result)
                self._refresh_single_tile(tx, ty)
                if result and "ошиб" not in result.lower() and "нельзя" not in result.lower():
                    self.refresh_quests()
            self.async_db.call(
                lambda db: db.water(self.session_id, tx, ty),
                on_ok=_ok
            )
        elif mode == 4:
            def _ok(result):
                self.interface.toast(result)
                self._refresh_single_tile(tx, ty)
                if result and "ошиб" not in result.lower() and "нельзя" not in result.lower():
                    self.refresh_quests()
            self.async_db.call(
                lambda db: (
                    db.harvest(self.session_id, tx, ty),
                    db.progress_quest(self.user_id, "HARVEST")
                )[0],
                on_ok=_ok
            )
    def update(self, dt):
        if not self.interface.is_panel_open():
            keys = pygame.key.get_pressed()
            speed_dt = self.player.speed * dt
            if keys[pygame.K_w] or keys[pygame.K_UP]:
                self.player.y -= speed_dt
            if keys[pygame.K_s] or keys[pygame.K_DOWN]:
                self.player.y += speed_dt
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                self.player.x -= speed_dt
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                self.player.x += speed_dt
        self.interface.update(dt)
    def draw_animals(self):
        if not getattr(self, "animals", None):
            return
        sw = self.screen.get_width()
        sh = self.screen.get_height()
        for a in self.animals:
            x = int(a.get("x", 0))
            y = int(a.get("y", 0))
            if x <= 0 or y <= 0:
                continue
            spr = a.get("sprite")
            if spr is None:
                name = a.get("name") or ""
                spr = self.atlas.load_animal(name)
                a["sprite"] = spr
            if not spr:
                continue
            screen_x = (x - 1) * TILE_SIZE - self.player.x + sw // 2
            screen_y = (y - 1) * TILE_SIZE - self.player.y + sh // 2
            draw_y = screen_y + TILE_SIZE - spr.get_height()
            self.screen.blit(spr, (screen_x, draw_y))
    def draw(self):
        self.screen.fill((0, 100, 0))
        sw = self.screen.get_width()
        sh = self.screen.get_height()
        left_world = self.player.x - sw // 2 - TILE_SIZE
        right_world = self.player.x + sw // 2 + TILE_SIZE
        top_world = self.player.y - sh // 2 - TILE_SIZE
        bottom_world = self.player.y + sh // 2 + TILE_SIZE
        x0 = max(1, int(left_world // TILE_SIZE) + 1)
        x1 = min(WORLD_SIZE[0], int(right_world // TILE_SIZE) + 2)
        y0 = max(1, int(top_world // TILE_SIZE) + 1)
        y1 = min(WORLD_SIZE[1], int(bottom_world // TILE_SIZE) + 2)
        for y in range(y0, y1):
            for x in range(x0, x1):
                tile = self.tiles.get((x, y))
                if not tile:
                    continue
                screen_x = (x - 1) * TILE_SIZE - self.player.x + sw // 2
                screen_y = (y - 1) * TILE_SIZE - self.player.y + sh // 2
                self.screen.blit(tile.sprite, (screen_x, screen_y))
        for (x, y), c in self.crops.items():
            spr = self.atlas.load_crop(c["name"], c["stage"])
            if not spr:
                continue
            screen_x = (x - 1) * TILE_SIZE - self.player.x + self.screen.get_width() // 2
            screen_y = (y - 1) * TILE_SIZE - self.player.y + self.screen.get_height() // 2
            screen_y = screen_y + TILE_SIZE - spr.get_height()
            self.screen.blit(spr, (screen_x, screen_y))
        overlay = self._watered_overlay
        if overlay:
            for (x, y), c in self.crops.items():
                if x < x0 or x >= x1 or y < y0 or y >= y1:
                    continue
                if c.get("watered_today"):
                    screen_x = (x - 1) * TILE_SIZE - self.player.x + self.screen.get_width() // 2
                    screen_y = (y - 1) * TILE_SIZE - self.player.y + self.screen.get_height() // 2
                    self.screen.blit(overlay, (screen_x, screen_y))
        self.draw_animals()
        for obj in sorted(self.objects, key=lambda o: (o.y + o.height_tiles, o.x)):
            screen_x = (obj.x - 1) * TILE_SIZE - self.player.x + self.screen.get_width() // 2
            screen_y = (obj.y - 1) * TILE_SIZE - self.player.y + self.screen.get_height() // 2
            foot_h = obj.height_tiles * TILE_SIZE
            spr = obj.sprite
            if spr:
                screen_y = screen_y + foot_h - spr.get_height()
                self.screen.blit(spr, (screen_x, screen_y))
        if not self.interface.is_panel_open():
            mx, my = pygame.mouse.get_pos()
            tx, ty = self.screen_to_tile(mx, my)
            if 1 <= tx <= WORLD_SIZE[0] and 1 <= ty <= WORLD_SIZE[1]:
                screen_x = (tx - 1) * TILE_SIZE - self.player.x + self.screen.get_width() // 2
                screen_y = (ty - 1) * TILE_SIZE - self.player.y + self.screen.get_height() // 2
                highlight_surf = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
                highlight_surf.fill((255, 255, 255, 60))
                self.screen.blit(highlight_surf, (screen_x, screen_y))
            hover = {"x": tx, "y": ty}
            tile = self.tiles.get((tx, ty))
            crop = self.crops.get((tx, ty))
            if crop:
                name = str(crop.get("name", ""))
                stage = crop.get("stage", 0)
                watered = "Полито" if (tile is not None and tile.state == "WATERED") else "Сухо"
                label = f"{name} {stage}/4 • {watered}"
            else:
                tile_state = tile.state if tile else "EMPTY"
                label = TILE_LABELS_RU.get(tile_state, "")
            text = self.font.render(label, True, (255, 255, 255))
            self.screen.blit(text, (mx + 10, my + 10))
            hover["tile_state"] = tile.state if tile else "EMPTY"
            hover["watered_today"] = (tile is not None and tile.state == "WATERED")
            if crop:
                hover["crop_name"] = crop["name"]
                hover["stage"] = crop["stage"]
            bld = self.building_at_tile(tx, ty)
            if bld:
                hover["building"] = bld.object_name
            self.interface.set_hover_info(hover, pygame.mouse.get_pos())
        else:
            self.interface.set_hover_info(None, pygame.mouse.get_pos())
        self.player.draw(self.screen)
        try:
            self.interface.set_tool_visual(getattr(self, "current_tool", "NONE"))
        except Exception:
            pass
        self.interface.draw(self.screen)
        pygame.display.flip()
    def handle_shop_buy(self, oid_or_action, qty=1, item_type=None):
        if not self.session_id:
            return
        qty = max(1, int(qty or 1))
        item_type = (item_type or "").upper().strip()
        if item_type in ("BUILDING", "ANIMAL"):
            try:
                oid = int(oid_or_action)
            except Exception:
                return
            try:
                item = getattr(self, "_shop_item_by_id", {}).get(int(oid))
                nm = ((item or {}).get("name") or "").lower()
                is_lvl2 = ("ур.2" in nm) or ("lvl2" in nm) or ("level 2" in nm) or ("2 ур" in nm)
                is_lvl34 = ("ур.3" in nm) or ("ур.4" in nm) or ("lvl 3" in nm) or ("lvl 4" in nm) or ("level 3" in nm) or ("level 4" in nm)
                if is_lvl34:
                    self.interface.toast("Доступно только улучшение до 2 уровня.", 2.5)
                    return
                if is_lvl2:
                    target = None
                    if ("дом" in nm) or ("house" in nm):
                        target = "HOUSE"
                    elif ("склад" in nm) or ("storage" in nm):
                        target = "STORAGE"
                    elif ("колод" in nm) or ("well" in nm):
                        target = "WELL"
                    if target:
                        self.inventory = self.db.get_inventory_dict(self.session_id)
                        need = {"PLANK": 15, "NAIL": 3}
                        for k, v in need.items():
                            if self.inventory.get(k, 0) < v:
                                self.interface.toast("Недостаточно ресурсов", 2.0)
                                return
                        self.interface.toast("Улучшение: проверяю материалы...", 1.8)
                        def work(db):
                            return db.upgrade_level2_building(self.session_id, target)
                        def done(res):
                            ok = bool(res.get("ok"))
                            msg = res.get("msg") or ("Улучшено!" if ok else "Не удалось улучшить.")
                            self.interface.toast(str(msg), 2.8)
                            if ok:
                                for k, v in need.items():
                                    self.inventory[k] = self.inventory.get(k, 0) - v
                                self.db.progress_quest(self.user_id, "UPGRADE")
                                self.need_reload_world = True
                                def _w2(db):
                                    return db.get_world_data(self.session_id)
                                def _d2(data):
                                    self.reload_world(data)
                                def _e2(e):
                                    print("[UPGRADE reload ERROR]", e)
                                self.async_db.call(_w2, _d2, _e2)
                                self.need_refresh_seed_inventory = True
                                self.refresh_money()
                                self.db.progress_quest(self.user_id, "BUILD")
                        def err(e):
                            print("[UPGRADE ERROR]", e)
                            self.interface.toast("Ошибка улучшения (см. консоль).", 2.5)
                        self._pending_place = None
                        return
                        self.async_db.call(work, done, err)
                        return
            except Exception as _e:
                print("[UPGRADE DETECT ERROR]", _e)
            self._pending_place = {"kind": item_type, "object_id": oid, "qty": qty}
            try:
                if "shop" in self.interface.panels:
                    self.interface.panels["shop"].visible = False
            except Exception:
                pass
            self.interface.toast("Выбери клетку на карте для постройки (ЛКМ). ПКМ/ESC — отмена.", 3.0)
            return
        def work(db):
            if item_type == "SPECIAL":
                act = str(oid_or_action).upper().strip()
                return f"NOT_IMPLEMENTED:{act}"
            oid = int(oid_or_action)
            return db.buy_item_oracle(self.session_id, oid, qty)
        def done(result):
            try:
                if isinstance(result, str) and result.startswith("NOT_IMPLEMENTED:"):
                    self.interface.toast("Эта кнопка ещё не подключена.", 2.5)
                    return
                self.need_refresh_seed_inventory = True
                self.need_reload_world = True
                self.refresh_money()
                if isinstance(result, str) and result.strip():
                    self.interface.toast(str(result), 2.5)
            except Exception as e:
                print("[SHOP DONE ERROR]", e)
        def err(e):
            print("[SHOP BUY ASYNC ERROR]", e)
            self.interface.toast("Ошибка покупки (см. консоль).", 3.0)
        self.async_db.call(work, done, err)
    def handle_shop_sell_all(self):
        if not self.session_id:
            return
        self.interface.toast("Продажа...")
        def worker():
            t0 = time.perf_counter()
            sold_cnt = 0
            try:
                items = self.db.get_inventory_items(self.session_id)
                for it in items:
                    if float(it.get("sell_price", 0) or 0) <= 0:
                        continue
                    qty = int(it.get("quantity", 0) or 0)
                    if qty <= 0:
                        continue
                    res = self.db.sell_item(self.session_id, int(it["object_id"]), qty)
                    if isinstance(res, str) and res:
                        sold_cnt += 1
                def apply():
                    self.interface.toast(f"Продано позиций: {sold_cnt}", 2.5)
                    self.need_refresh_seed_inventory = True
                    self.need_reload_world = True
                    self.refresh_money()
                self._enqueue_ui(apply)
            except Exception as e:
                self._enqueue_ui(lambda: self.interface.toast(f"Ошибка продажи: {e}", 3.0))
            finally:
                dt = (time.perf_counter() - t0) * 1000.0
                if dt > 250:
                    print(f"[PERF] handle_shop_sell_all took {dt:.0f} ms")
        threading.Thread(target=worker, daemon=True).start()
    def refresh_quests(self):
        def _ok(quests):
            self.interface.load_quests(quests)
            self.interface.toast(f"Квестов: {len(quests)}", 2.0)
        self.async_db.call(
            lambda db: db.get_quests(self.user_id),
            on_ok=_ok
        )
    def refresh_quests_throttled(self, cooldown_ms=700):
        now = pygame.time.get_ticks()
        if now - self._last_quests_refresh >= cooldown_ms:
            self._last_quests_refresh = now
            self.refresh_quests()
    def refresh_money(self):
        def _ok(st):
            if st:
                self.money = st.get("MONEY", self.money)
                self.interface.update_data(
                    getattr(self.interface, "day", 1),
                    self.money,
                    getattr(self.interface, "energy", 100),
                    getattr(self.interface, "current_tool_name", "PLOW"),
                    getattr(self.interface, "season", "Vesna"),
                    getattr(self.interface, "weather", "Solnechno"),
                )
        self.async_db.call(
            lambda db: db.get_status_light(self.session_id),
            on_ok=_ok
        )
        
    def claim_quest(self, user_quest_id):
        def _ok(msg):
            self.interface.toast(msg or "Награда получена", 2.5)
            self.refresh_money()
            self.refresh_quests()

        def _err(e):
            # ВАЖНО: раньше ошибки молча терялись, поэтому казалось, что кнопка не работает
            self.interface.toast(f"Ошибка награды: {e}", 3.0)
            print("[QUEST CLAIM ERROR]", e)

        self.async_db.call(
            lambda db: db.claim_quest_reward(int(self.user_id), int(user_quest_id)),
            on_ok=_ok,
            on_err=_err
        )



    def refresh_shop_async(self):
        if self._shop_loading or not self.session_id:
            return
        self._shop_loading = True
        self.interface.toast("Загрузка магазина...")
        def work(db):
            building_items = db.get_store_items(["BUILDING"])
            self.coop_object_id = None
            for it in building_items:
                name = (it.get("name") or "").lower()
                if "курят" in name or "chicken" in name or "hen" in name or "coop" in name:
                    self.coop_object_id = int(it["object_id"])
                    break
            return {
                "SEED": db.get_store_items(["SEED"]),
                "BUILDING": building_items,
                "ANIMAL": db.get_store_items(["ANIMAL"]),
                "TOOL": db.get_store_items(["TOOL", "PRODUCT", "MATERIAL"]),
            }
        def done(items_by_cat):
            try:
                self._shop_items_by_cat = items_by_cat or {}
                self._shop_item_by_id = {}
                if isinstance(items_by_cat, dict):
                    for _cat, _items in items_by_cat.items():
                        for it in (_items or []):
                            try:
                                self._shop_item_by_id[int(it.get("object_id"))] = it
                            except Exception:
                                pass
                if "shop" in self.interface.panels:
                    self.interface.panels["shop"].load_items(items_by_cat)
            except Exception as e:
                print("[SHOP UI ERROR]", e)
        def err(e):
            print("[SHOP ASYNC ERROR]", e)
        self.async_db.call(work, done, err)
    def refresh_craft_async(self):
        if self._craft_loading or not self.session_id:
            return
        self._craft_loading = True
        self.interface.toast("Загрузка рецептов...", 2.0)
        def worker():
            try:
                recipes = self.db.get_recipes()
                inv = self.db.get_inventory_items(self.session_id)
                def apply():
                    cp = self.interface.panels.get("craft")
                    if cp:
                        cp.load_recipes(recipes, inv)
                    self._craft_loaded = True
                    self.interface.toast("Рецепты загружены", 2.0)
                self._enqueue_ui(apply)
            except Exception as e:
                self._enqueue_ui(lambda: self.interface.toast(f"Ошибка крафта: {e}", 3.0))
            finally:
                self._craft_loading = False
        threading.Thread(target=worker, daemon=True).start()
    def refresh_status_async(self):
        if not self.session_id:
            return
        def _ok(st):
            if not isinstance(st, dict) or not st:
                return
            old_day = self.day
            old_weather_name = getattr(self, "weather", None)
            old_weather_id = getattr(self, "_last_weather_id", None)
            self.day = st.get("CURRENT_DAY", self.day)
            self.energy = st.get("ENERGY", self.energy)
            self.money = st.get("MONEY", self.money)
            self.season = st.get("SEASON", self.season)
            self.weather = st.get("WEATHER", self.weather)
            self._last_status_day = self.day
            self._last_weather_id = st.get("WEATHER_ID", old_weather_id)
            self._last_weather_name = self.weather
            try:
                self.interface.update_data(
                    self.day,
                    self.money,
                    self.energy,
                    getattr(self, "current_tool", "NONE"),
                    self.season,
                    self.weather,
                )
            except Exception:
                pass
            if self.day != old_day or self.weather != old_weather_name or self._last_weather_id != old_weather_id:
                self.apply_weather_effects(st)
        def _err(e):
            try:
                self.interface.toast(f"Статус/погода: {e}", 2.0)
            except Exception:
                pass
        self.async_db.call(lambda db: db.get_status_light(self.session_id), on_ok=_ok, on_err=_err)
    def apply_weather_effects(self, st: dict):
        try:
            day = int(st.get("CURRENT_DAY", self.day))
        except Exception:
            day = self.day
        weather_name = (st.get("WEATHER") or self.weather or "").lower()
        weather_id = st.get("WEATHER_ID", None)
        is_rain = ("дожд" in weather_name) or (weather_id == 2)
        if is_rain and self._rain_applied_day != day:
            self._rain_applied_day = day
            self._apply_rain_autowater_async(day)
        if ("жар" in weather_name) or (weather_id == 3):
            try:
                self.interface.toast("Жара: следи за поливом", 2.0)
            except Exception:
                pass
        if ("замор" in weather_name) or ("мороз" in weather_name) or (weather_id == 4):
            try:
                self.interface.toast("Заморозки: теплолюбивые культуры не растут", 2.0)
            except Exception:
                pass
    def _apply_rain_autowater_async(self, day: int):
        if not self.session_id:
            return
        crop_tiles = list((self.crops or {}).keys())
        if not crop_tiles:
            return
        try:
            self.interface.toast("Дождь: автополив грядок...", 2.0)
        except Exception:
            pass
        sid = int(self.session_id)
        def work(db):
            n = 0
            for (x, y) in crop_tiles:
                try:
                    db.water(sid, int(x), int(y))
                    n += 1
                except Exception:
                    continue
            return n
        def ok(n):
            try:
                for (x, y) in crop_tiles:
                    t = self.tiles.get((int(x), int(y)))
                    if t:
                        t.state = "WATERED"
                self.interface.toast(f"Дождь: полито грядок: {int(n)}", 2.0)
            except Exception:
                pass
        self.async_db.call(work, on_ok=ok, on_err=lambda e: self.interface.toast(f"Дождь: ошибка автополива: {e}", 2.5))
    def _check_energy_end_day(self):
        if self.energy > 0:
            return
        if self.interface.is_panel_open():
            return
        if self.interface.confirm.visible:
            return
        def do_sleep():
            self.handle_sleep()
        self.interface.confirm.open(
            self.screen,
            "Завершить день и восстановить силы?",
            on_yes=do_sleep,
            on_no=lambda: None
        )
    def set_tool_mode(self, mode: int):
        try:
            mode = int(mode)
        except Exception:
            mode = 0
        if mode not in (0, 1, 2, 3, 4):
            mode = 0
        self.tool_mode = mode
        self.selected_action = mode
        self.action_mode = mode
        self.current_action = mode
        self.current_tool = {
            0: "NONE",
            1: "PLOW",
            2: "SEED",
            3: "WATER",
            4: "HARVEST",
        }.get(mode, "NONE")
        if hasattr(self, "interface") and self.interface and hasattr(self.interface, "set_tool_visual"):
            try:
                self.interface.set_tool_visual(self.current_tool)
            except Exception:
                pass
        self.selected_action = mode
        self.action_mode = mode
        self.current_action = mode
        self.current_tool = {
            1: "PLOW",
            2: "SEED",
            3: "WATER",
            4: "HARVEST",
        }.get(mode, "PLOW")
    def _cycle_seed(self, delta: int = 1):
        seeds = getattr(self.interface, "seed_inventory", None) or []
        filtered = []
        for s in seeds:
            cnt = int(s.get("count", s.get("quantity", 0)) or 0)
            if cnt > 0:
                filtered.append(s)
        if not filtered:
            self.selected_seed = None
            self.selected_seed_index = 0
            self.interface.toast("Нет семян в инвентаре", 1.2)
            return
        try:
            idx = int(getattr(self, "selected_seed_index", 0))
        except Exception:
            idx = 0
        idx = (idx + int(delta)) % len(filtered)
        self.selected_seed_index = idx
        self.selected_seed = filtered[idx]
        name = (self.selected_seed.get("name") or "SEED").replace("_", " ").title()
        cnt = int(self.selected_seed.get("count", self.selected_seed.get("quantity", 0)) or 0)
        self.interface.toast(f"Семена: {name} ({cnt})", 1.0)
    def run(self, user_id):
        print("[DEBUG] RUN method started.")
        self.start_game_session(user_id)
        if not self.running:
            print("[DEBUG] Game running is False. Exiting run method.")
            return
        print("[DEBUG] Entering main game loop.")
        while self.running:
            self.async_db.pump()
            dt = self.clock.tick(self.FPS) / 1000.0
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                    try:
                        self.db.close()
                    except Exception:
                        pass
                    return
                if ev.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
                    self.last_input_time = pygame.time.get_ticks()
                if ev.type == pygame.KEYDOWN and not self.interface.is_panel_open():
                    if ev.key == pygame.K_0:
                        self.set_tool_mode(0); self.interface.toast("Режим: Нет (0)", 1.0); continue
                    if ev.key == pygame.K_1:
                        self.set_tool_mode(1); self.interface.toast("Режим: Вспахать (1)", 1.0); continue
                    if ev.key == pygame.K_2:
                        self.set_tool_mode(2); self.interface.toast("Режим: Посадка (2)", 1.0); continue
                    if ev.key == pygame.K_3:
                        self.set_tool_mode(3); self.interface.toast("Режим: Полив (3)", 1.0); continue
                    if ev.key == pygame.K_4:
                        self.set_tool_mode(4); self.interface.toast("Режим: Сбор (4)", 1.0); continue
                if self.interface.handle_events(ev):
                    continue
                if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    tx, ty = self.screen_to_tile(*ev.pos)
                    if self.handle_world_click(tx, ty, 1):
                        continue
                    if getattr(self, "_pending_place", None):
                        self._place_pending_at(tx, ty)
                        continue
                    building = self.building_at_tile(tx, ty)
                    if building:
                        self.open_building(building)
                        continue
                    self.apply_action(tx, ty)
                    continue
                if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3:
                    if getattr(self, "_pending_place", None):
                        self._pending_place = None
                        self.interface.toast("Размещение отменено.", 2.0)
                        continue
                    self.set_tool_mode(0)
                    tx, ty = self.screen_to_tile(*ev.pos)
                    self.handle_world_click(tx, ty, 3)
                elif ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        if getattr(self, "_pending_place", None):
                            self._pending_place = None
                            self.interface.toast("Размещение отменено.", 2.0)
                            continue
                    if ev.key in (pygame.K_0, pygame.K_ESCAPE):
                        self.set_tool_mode(0)
                        continue
                    if ev.key == pygame.K_1:
                        self.set_tool_mode(1)
                        self.interface.toast("Режим: Вспахать (1)", 1.0)
                        continue
                    elif ev.key == pygame.K_2:
                        self.set_tool_mode(2)
                        self.interface.toast("Режим: Посадка (2)", 1.0)
                        continue
                    elif ev.key == pygame.K_3:
                        self.set_tool_mode(3)
                        self.interface.toast("Режим: Полив (3)", 1.0)
                        continue
                    elif ev.key == pygame.K_4:
                        self.set_tool_mode(4)
                        self.interface.toast("Режим: Сбор (4)", 1.0)
                        continue
                    if ev.key == pygame.K_p and getattr(self, "tool_mode", 0) == 2:
                        self._cycle_seed(1)
                        continue
                    if ev.key == pygame.K_ESCAPE:
                        for p in self.interface.panels.values():
                            p.hide()
                        continue
                    if ev.key == pygame.K_c:
                        if self.interface.is_panel_open():
                            self.interface.close_all_panels()
                        else:
                            self.interface.open_panel("craft")
                        continue
                    if ev.key == pygame.K_n:
                        self.handle_sleep()
                        continue
                    if ev.key == pygame.K_i:
                        self.interface.open_inventory()
                        continue
                    if ev.key == pygame.K_q:
                        self.interface.open_quests()
                        continue
                    if ev.key == pygame.K_m:
                        self.interface.open_map()
                        continue
                    if ev.key == pygame.K_h:
                        self.interface.open_help()
                        continue
                    if ev.key == pygame.K_b:
                        self.interface.open_shop()
                        continue
                    if ev.key == pygame.K_ESCAPE:
                        if self.interface.is_panel_open():
                            for p in self.interface.panels.values(): p.hide()
                        else:
                            pass
                        continue
                    elif ev.key == pygame.K_b:
                        if self.interface.is_panel_open():
                            for p in self.interface.panels.values(): p.hide()
                        else:
                            self.interface.open_shop()
                        continue
                    if self.interface.is_panel_open(): continue
                    elif ev.key == pygame.K_e:
                        tx, ty = self.screen_to_tile(*pygame.mouse.get_pos())
                        for a in (getattr(self, "animals", []) or []):
                            if int(a["x"]) == int(tx) and int(a["y"]) == int(ty):
                                self.interface.toast("Животное: ЛКМ — корм, ПКМ — сбор", 2.0)
                                break
                        else:
                            self.apply_action(tx, ty)
                        continue
                    if self.interface.is_panel_open(): continue
                    match ev.key:
                        case pygame.K_e:
                            tx, ty = self.screen_to_tile(*pygame.mouse.get_pos())
                            tile = self.tiles.get((tx, ty))
                            action_performed = False
                            building = self.building_at_tile(tx, ty)
                            if building:
                                object_name = building.object_id
                                if "BARN" in object_name:
                                    self.interface.open_inventory()
                                    self.interface.toast("Sklad otkrit!", 2.0)
                                    action_performed = True
                                elif "HOUSE" in object_name:
                                    self.interface.toast("Eto moy dom. Craft i prochee tut.", 2.0)
                                    action_performed = True
                                elif "WELL" in object_name:
                                    self.interface.toast("Nabil vodu. +10 Energy")
                                    action_performed = True
                                    self.need_reload_world = True
                                    self.show_loading_on_reload = True
                            if not action_performed:
                                if self.current_tool == "SEED" and self.selected_seed:
                                    tile = self.tiles.get((tx, ty))
                                    if tile and tile.state == "PLOWED":
                                        def _ok(result):
                                            self.interface.toast(result, 2.0)
                                            self.need_reload_world = True
                                            self.need_refresh_seed_inventory = True
                                        self.async_db.call(
                                            lambda db: db.plant(self.session_id, self.selected_seed["object_id"], tx, ty),
                                            on_ok=_ok
                                        )
                                    else:
                                        self.interface.toast("Nel'zya posadit': ploska ne vspahana", 2.0)
                                else:
                                    self.apply_action(tx, ty)
            while self._ui_queue:
                try:
                    self._ui_queue.popleft()()
                except Exception:
                    pass
            shop = self.interface.panels.get("shop")
            shop_visible = bool(shop and shop.visible)
            if shop_visible and not self._last_shop_visible:
                self._shop_loaded = False
                self.refresh_shop_async()
            self._last_shop_visible = shop_visible
            now_ms = pygame.time.get_ticks()
            if self.need_refresh_seed_inventory and now_ms - self._seed_inv_refresh_at > 800:
                self._seed_inv_refresh_at = now_ms
                try:
                    self.interface.load_seed_inventory(self.db.get_seed_inventory(self.session_id))
                finally:
                    self.need_refresh_seed_inventory = False
            self.update(dt)
            self.tick_timer += dt
            self.world_refresh_timer += dt
            self.status_refresh_timer += dt
            if self.session_id and self.status_refresh_timer >= self.STATUS_REFRESH_INTERVAL:
                self.status_refresh_timer = 0.0
                self.refresh_status_async()
            if self.soft_reload_pending:
                self.soft_reload_timer += dt
                if self.soft_reload_timer >= self.SOFT_RELOAD_DELAY:
                    self.reload_world()
                    self.soft_reload_pending = False
                    self.soft_reload_timer = 0.0
            if self.session_id and self.tick_timer >= 1.0:
                self.tick_timer = 0.0
                self.async_db.call(
                    lambda db: db.tick(self.session_id)
                )
            if self.need_reload_world:
                if self.show_loading_on_reload:
                    self._pump_loading("Обновление мира...")
                    self.reload_world()
                    self.show_loading_on_reload = False
                else:
                    self.soft_reload_pending = True
                    self.soft_reload_timer = 0.0
                self.need_reload_world = False
            try:
                while self._ui_queue:
                    fn = self._ui_queue.popleft()
                    try:
                        fn()
                    except Exception as e:
                        print("[UI_QUEUE] callback error:", e)
            except Exception as e:
                print("[UI_QUEUE] drain error:", e)
            shop = self.interface.panels.get("shop")
            if shop and hasattr(shop, "set_player_coins"):
                shop.set_player_coins(self.money)
            self.draw()
            self._check_energy_end_day()
            if pygame.time.get_ticks() - self.last_input_time > self.IDLE_LIMIT_MS:
                self.db.end_session(self.session_id)
                print("[Game] Session closed due to idle.")
                self.running = False
        self.close_session()