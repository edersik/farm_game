import pygame
import os

os.makedirs("sprites/ui", exist_ok=True)
if not pygame.font.get_init():
    pygame.font.init()

WHITE = (255, 255, 255)
BROWN = (139, 69, 19)
BLACK = (0, 0, 0)
GRAY = (150, 150, 150)
GREEN = (0, 150, 0)
LIGHT_GREEN = (150, 255, 150)

try:
    FONT = pygame.font.Font("sprites/ui/pixel_font.ttf", 24)
    SMALL_FONT = pygame.font.Font("sprites/ui/pixel_font.ttf", 18)
except:
    FONT = pygame.font.SysFont("Arial", 24)
    SMALL_FONT = pygame.font.SysFont("Arial", 18)

def _sanitize_quest_title(raw_title: str) -> str:
    title = str(raw_title or "").strip()
    if not title:
        return "Квест"
    if title.startswith("EVENT|"):
        parts = title.split("|")
        if len(parts) >= 2 and parts[1].strip():
            return parts[1].strip()
        return "Квест"
    known = {"PLOW", "WATER", "HARVEST", "SLEEP", "CRAFT", "BUY", "BUILD", "UPGRADE"}
    for sep in ("|", "I"):
        if sep in title:
            left, right = title.split(sep, 1)
            if left.strip().upper() in known and right.strip():
                return right.strip()
    return title

class Button(pygame.sprite.Sprite):
    def __init__(self, x, y, size, icon_path, action, is_tool=False, tool_name=""):
        super().__init__()
        self.image = pygame.Surface(size, pygame.SRCALPHA)
        self.size = size
        self.image.fill(BROWN)
        pygame.draw.rect(self.image, BLACK, self.image.get_rect(), 2)
        self.rect = self.image.get_rect(topleft=(x, y))
        self.action = action
        self.is_tool = is_tool
        self.tool_name = tool_name
        self.is_selected = False
        try:
            if icon_path and os.path.exists(icon_path):
                icon = pygame.image.load(icon_path).convert_alpha()
                self.icon = pygame.transform.scale(icon, (size[0] - 6, size[1] - 6))
            else:
                self.icon = FONT.render("?", True, WHITE)
                self.icon_rect = self.icon.get_rect(center=(size[0] // 2, size[1] // 2))
        except Exception as e:
            print(f"[UI ERROR] Icon load failed for {icon_path}: {e}")
            self.icon = FONT.render("?", True, WHITE)
            self.icon_rect = self.icon.get_rect(center=(size[0] // 2, size[1] // 2))
        self._update_image()

    def _update_image(self):
        self.image.fill(BROWN)
        if self.is_selected:
            self.image.fill((100, 180, 255))
        pygame.draw.rect(self.image, BLACK, self.image.get_rect(), 2)
        if hasattr(self, "icon"):
            if isinstance(self.icon, pygame.Surface):
                self.image.blit(self.icon, (3, 3))
            else:
                self.image.blit(self.icon, self.icon_rect)

    def set_selected(self, selected):
        if self.is_tool:
            self.is_selected = selected
            self._update_image()

    def handle_click(self, pos):
        if self.rect.collidepoint(pos):
            self.action()
            return True
        return False

class Panel:
    def __init__(self, x, y, w, h, title):
        self.rect = pygame.Rect(x, y, w, h)
        self.title = title
        self.visible = False
        self.close_rect = pygame.Rect(self.rect.right - 44, self.rect.y + 10, 34, 34)

    def show(self): self.visible = True
    def hide(self): self.visible = False

    def draw(self, screen):
        if not self.visible:
            return
        overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        screen.blit(overlay, (0, 0))
        pygame.draw.rect(screen, (200, 190, 180), self.rect, border_radius=10)
        pygame.draw.rect(screen, (80, 60, 40), self.rect, 4, border_radius=10)
        t = FONT.render(self.title, True, (80, 60, 40))
        screen.blit(t, (self.rect.centerx - t.get_width() // 2, self.rect.y + 15))
        pygame.draw.rect(screen, (180, 80, 80), self.close_rect, border_radius=6)
        x_txt = FONT.render("X", True, WHITE)
        screen.blit(
            x_txt,
            (self.close_rect.centerx - x_txt.get_width() // 2,
             self.close_rect.centery - x_txt.get_height() // 2),
        )
        self.draw_content(screen)

    def draw_content(self, screen):
        pass

    def handle_click(self, pos):
        if not self.visible:
            return False
        if self.close_rect.collidepoint(pos):
            self.hide()
            return True
        if self.rect.collidepoint(pos):
            return True
        self.hide()
        return True

class InventoryPanel(Panel):
    def __init__(self, x, y, w, h):
        super().__init__(x, y, w, h, "Инвентарь")
        self.seed_inventory = []

    def load_seed_inventory(self, data):
        self.seed_inventory = data
        print(f"[UI] Inventory loaded with {len(data)} seed types.")

    def draw_content(self, screen):
        start_y = self.rect.y + 60
        start_x = self.rect.x + 20
        line_height = 30
        header = SMALL_FONT.render("Семена (SEED INVENTORY):", True, BLACK)
        screen.blit(header, (start_x, start_y))
        current_y = start_y + line_height
        if not self.seed_inventory:
            no_items = SMALL_FONT.render("Инвентарь семян пуст.", True, GRAY)
            screen.blit(no_items, (start_x, current_y))
            return
        for item in self.seed_inventory:
            display_name = item["name"].replace("_", " ").title()
            cnt = item.get("count", item.get("quantity", 0))
            text = f"{display_name}: {cnt} шт."
            text_surf = SMALL_FONT.render(text, True, BLACK)
            item_rect = pygame.Rect(start_x, current_y, self.rect.width - 40, line_height - 5)
            pygame.draw.rect(screen, (230, 230, 230), item_rect, border_radius=5)
            screen.blit(text_surf, (start_x + 10, current_y + 5))
            current_y += line_height

class ShopPanel:
    def __init__(self, x, y, w, h, on_buy=None, on_sell_all=None, font=None, **kwargs):
        import pygame
        self.rect = pygame.Rect(x, y, w, h)
        self.visible = False
        self.on_buy = on_buy
        self.on_sell_all = on_sell_all
        self.font = font if font is not None else pygame.font.SysFont("arial", 18)
        self.items_by_cat = {"SEED": [], "BUILDING": [], "ANIMAL": [], "TOOL": []}
        self.active_cat = "SEED"
        self.qty = 1
        self._cat_buttons = []
        self._buy_buttons = []
        self._special_buttons = []
        self.pad = 10
        self.line_h = 26
        self._close_rect = pygame.Rect(self.rect.right - 34, self.rect.y + 8, 24, 24)
        self.player_money = 0

    def set_player_money(self, money):
        try:
            self.player_money = int(money)
        except Exception:
            self.player_money = 0

    def set_callbacks(self, on_buy=None, on_sell_all=None):
        self.on_buy = on_buy
        self.on_sell_all = on_sell_all

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def toggle(self):
        self.visible = not self.visible

    def load_items(self, data):
        if isinstance(data, dict):
            for k in self.items_by_cat.keys():
                self.items_by_cat[k] = list(data.get(k, []))
        elif isinstance(data, list):
            self.items_by_cat["SEED"] = list(data)
        else:
            return
        def _is_lvl34(item):
            name = (item.get("name") or "").lower()
            return ("ур.3" in name) or ("ур.4" in name) or ("lvl 3" in name) or ("lvl 4" in name) or ("level 3" in name) or ("level 4" in name)
        try:
            for _cat in list(self.items_by_cat.keys()):
                self.items_by_cat[_cat] = [it for it in self.items_by_cat[_cat] if not _is_lvl34(it)]
        except Exception:
            pass
        if not self.items_by_cat.get(self.active_cat):
            for k in ["SEED", "BUILDING", "ANIMAL", "TOOL"]:
                if self.items_by_cat.get(k):
                    self.active_cat = k
                    break

    def handle_click(self, mouse_pos):
        if not self.visible:
            return False
        if not self.rect.collidepoint(mouse_pos):
            return False
        if self._close_rect.collidepoint(mouse_pos):
            self.visible = False
            return True
        for cat, r in self._cat_buttons:
            if r.collidepoint(mouse_pos):
                self.active_cat = cat
                return True
        if hasattr(self, "_qty_minus") and self._qty_minus.collidepoint(mouse_pos):
            self.qty = max(1, self.qty - 1)
            return True
        if hasattr(self, "_qty_plus") and self._qty_plus.collidepoint(mouse_pos):
            self.qty = min(99, self.qty + 1)
            return True
        for r, oid, typ in self._buy_buttons:
            if r.collidepoint(mouse_pos):
                if self.on_buy:
                    self.on_buy(oid, self.qty, typ)
                return True
        for r, action in self._special_buttons:
            if r.collidepoint(mouse_pos):
                if self.on_buy:
                    self.on_buy(str(action), 1, "SPECIAL")
                return True
        if hasattr(self, "_sell_all_btn") and self._sell_all_btn.collidepoint(mouse_pos):
            if self.on_sell_all:
                self.on_sell_all()
            return True
        return True

    def draw(self, screen):
        if not self.visible:
            return
        pygame.draw.rect(screen, (25, 25, 25), self.rect, border_radius=10)
        pygame.draw.rect(screen, (90, 90, 90), self.rect, 2, border_radius=10)
        x0 = self.rect.x + self.pad
        y = self.rect.y + self.pad
        title = self.font.render("Магазин", True, (240, 240, 240))
        screen.blit(title, (x0, y))
        pygame.draw.rect(screen, (80, 80, 80), self._close_rect, border_radius=4)
        txt = SMALL_FONT.render("X", True, (220, 220, 220))
        screen.blit(txt, (self._close_rect.x + 7, self._close_rect.y + 3))
        y += 30
        self._cat_buttons = []
        tabs = [("SEED", "Семена"), ("BUILDING", "Постройки"), ("ANIMAL", "Животные"), ("TOOL", "Инструменты")]
        tx = x0
        for key, label in tabs:
            w = 120
            r = pygame.Rect(tx, y, w, 26)
            self._cat_buttons.append((key, r))
            is_active = (key == self.active_cat)
            pygame.draw.rect(screen, (60, 60, 60) if is_active else (40, 40, 40), r, border_radius=6)
            pygame.draw.rect(screen, (110, 110, 110), r, 1, border_radius=6)
            t = self.font.render(label, True, (250, 250, 250))
            screen.blit(t, (r.x + 8, r.y + 4))
            tx += w + 8
        y += 36
        self._qty_minus = pygame.Rect(x0, y, 26, 26)
        self._qty_plus = pygame.Rect(x0 + 140, y, 26, 26)
        pygame.draw.rect(screen, (45, 45, 45), self._qty_minus, border_radius=6)
        pygame.draw.rect(screen, (45, 45, 45), self._qty_plus, border_radius=6)
        pygame.draw.rect(screen, (110, 110, 110), self._qty_minus, 1, border_radius=6)
        pygame.draw.rect(screen, (110, 110, 110), self._qty_plus, 1, border_radius=6)
        screen.blit(self.font.render("-", True, (240, 240, 240)), (self._qty_minus.x + 9, self._qty_minus.y + 3))
        screen.blit(self.font.render("+", True, (240, 240, 240)), (self._qty_plus.x + 8, self._qty_plus.y + 3))
        screen.blit(self.font.render(f"Кол-во: {self.qty}", True, (240, 240, 240)), (x0 + 36, y + 4))
        y += 36
        self._buy_buttons = []
        items = self.items_by_cat.get(self.active_cat, [])
        if not items:
            screen.blit(self.font.render("Нет товаров в этой категории.", True, (200, 200, 200)), (x0, y))
            return
        y_max = self.rect.bottom - self.pad - 40
        for it in items:
            if y > y_max:
                break
            oid = int(it.get("object_id"))
            name = str(it.get("name", ""))
            price = it.get("price", 0)
            line = self.font.render(f"{name} — {price} мон.", True, (235, 235, 235))
            screen.blit(line, (x0, y))
            btn = pygame.Rect(self.rect.right - self.pad - 110, y - 2, 110, 24)
            total_cost = int(price) * int(self.qty)
            can_afford = self.player_money >= total_cost
            fill = (50, 70, 50) if can_afford else (55, 55, 55)
            stroke = (120, 160, 120) if can_afford else (120, 120, 120)
            pygame.draw.rect(screen, fill, btn, border_radius=6)
            pygame.draw.rect(screen, stroke, btn, 1, border_radius=6)
            screen.blit(self.font.render("Купить", True, (255, 255, 255)), (btn.x + 25, btn.y + 3))
            self._buy_buttons.append((btn, oid, self.active_cat))
            y += self.line_h
        self._sell_all_btn = pygame.Rect(x0, self.rect.bottom - self.pad - 28, 160, 26)
        pygame.draw.rect(screen, (70, 50, 50), self._sell_all_btn, border_radius=6)
        pygame.draw.rect(screen, (160, 120, 120), self._sell_all_btn, 1, border_radius=6)
        screen.blit(self.font.render("Продать всё", True, (255, 255, 255)),
                    (self._sell_all_btn.x + 18, self._sell_all_btn.y + 4))

class QuestPanel(Panel):
    def __init__(self, x, y, w, h):
        super().__init__(x, y, w, h, "Квесты")
        self.quests = []
        self.on_claim = None
        self._claim_buttons = []
        self.quest_scroll = 0
        self.quest_item_height = 110

    def draw_content(self, screen):
        self._claim_buttons = []
        x = self.rect.x + 20
        y = self.rect.y + 60
        if not self.quests:
            t = FONT.render("Нет квестов", True, (60, 40, 20))
            screen.blit(t, (x, y))
            return
        y = y - self.quest_scroll
        start_y = self.rect.y + 60
        panel_height = self.rect.height - 60
        for q in self.quests:
            qid = q.get("user_quest_id") or q.get("userQuestId") or q.get("id") or q.get("quest_id")
            raw_title = q.get("title") or q.get("name") or q.get("description") or f"Квест {qid}"
            title = _sanitize_quest_title(raw_title)
            prog = int(q.get("progress") or 0)
            target = int(q.get("target_amount") or q.get("target") or 0)
            status = (q.get("status") or "ACTIVE").upper()
            reward = int(q.get("reward_coins") or q.get("reward") or 0)
            if y + self.quest_item_height < start_y:
                y += self.quest_item_height
                continue
            if y > start_y + panel_height:
                break
            card_w = self.rect.width - 40
            card_h = 70
            pygame.draw.rect(screen, (40, 40, 40), (x, y, card_w, card_h), border_radius=6)
            if status == "COMPLETED":
                title_color = (0, 200, 0)
            elif status == "CLAIMED":
                title_color = (140, 140, 140)
            else:
                title_color = (255, 255, 255)
            description_text = title
            if len(description_text) > 30:
                description_text = description_text[:27] + "..."
            self.draw_text(screen, description_text, x + 10, y + 8, title_color)
            progress_text = f"{prog} / {target}"
            self.draw_text(screen, f"Прогресс: {progress_text}", x + 10, y + 32, (200, 200, 200))
            self.draw_text(screen, f"Награда: {reward} монет", x + 10, y + 52, (255, 215, 0))
            if status == "COMPLETED":
                btn_x = x + card_w - 130
                btn_y = y + 22
                btn_w = 120
                btn_h = 30
                btn_rect = pygame.Rect(btn_x, btn_y, btn_w, btn_h)
                pygame.draw.rect(screen, (70, 140, 70), btn_rect, border_radius=8)
                pygame.draw.rect(screen, (40, 90, 40), btn_rect, 2, border_radius=8)
                btn_text = FONT.render("Забрать", True, (255, 255, 255))
                screen.blit(
                    btn_text,
                    (btn_x + (btn_w - btn_text.get_width()) // 2,
                     btn_y + (btn_h - btn_text.get_height()) // 2),
                )
                self._claim_buttons.append((btn_rect, qid))
            y += self.quest_item_height
        total_content_height = len(self.quests) * self.quest_item_height
        if total_content_height > panel_height:
            scrollbar_x = self.rect.right - 10
            scrollbar_y = self.rect.top + 60
            scrollbar_width = 6
            scrollbar_height = panel_height
            pygame.draw.rect(screen, (80, 80, 80), (scrollbar_x, scrollbar_y, scrollbar_width, scrollbar_height))
            max_scroll = max(0, total_content_height - panel_height)
            if max_scroll > 0:
                thumb_pos = int((self.quest_scroll / max_scroll) * (scrollbar_height - 20)) + scrollbar_y
                thumb_height = max(20, (panel_height // total_content_height) * scrollbar_height)
                pygame.draw.rect(screen, (120, 120, 120), (scrollbar_x, thumb_pos, scrollbar_width, thumb_height))

    def draw_text(self, screen, text, x, y, color):
        text_surf = SMALL_FONT.render(str(text), True, color)
        screen.blit(text_surf, (x, y))

    def handle_event(self, event):
        if not self.visible:
            return False
        if event.type == pygame.MOUSEWHEEL:
            content_h = len(self.quests) * self.quest_item_height
            view_h = self.rect.height - 60
            max_scroll = max(0, content_h - view_h)
            self.quest_scroll -= event.y * 30
            self.quest_scroll = max(0, min(self.quest_scroll, max_scroll))
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self.handle_click(event.pos)
        return False

    def handle_click(self, mouse_pos):
        if not self.visible:
            return False
        close_rect = pygame.Rect(self.rect.right - 40, self.rect.y + 10, 30, 30)
        if close_rect.collidepoint(mouse_pos):
            self.hide()
            return True
        for rect, qid in self._claim_buttons:
            if rect.collidepoint(mouse_pos):
                if self.on_claim:
                    self.on_claim(int(qid))
                return True
        return self.rect.collidepoint(mouse_pos)

class MapPanel(Panel):
    def __init__(self, x, y, w, h):
        super().__init__(x, y, w, h, "Карта Фермы")

    def draw_content(self, screen):
        x0 = self.rect.x + 40
        y0 = self.rect.y + 70
        title = FONT.render("Обзор фермы", True, (60, 40, 20))
        screen.blit(title, (x0, y0))
        y = y0 + 40
        cell = 14
        for row in range(10):
            for col in range(10):
                r = pygame.Rect(x0 + col * cell, y + row * cell, cell - 1, cell - 1)
                pygame.draw.rect(screen, (90, 140, 90), r)
        y += 10 * cell + 20
        legend = [
            ("Зелёное — трава", (90, 140, 90)),
            ("Коричневое — грядка", (140, 100, 60)),
            ("Синее — полито", (80, 120, 180)),
        ]
        for text, col in legend:
            pygame.draw.rect(screen, col, (x0, y, 14, 14))
            screen.blit(SMALL_FONT.render(text, True, BLACK), (x0 + 22, y - 2))
            y += 22

class HelpPanel(Panel):
    def __init__(self, x, y, w, h):
        super().__init__(x, y, w, h, "Справка")
        self.lines = []
        self.scroll = 0
        self.line_h = 22
        self._build_text()

    def _wrap(self, text, max_px):
        words = str(text).split(" ")
        out = []
        cur = ""
        for w in words:
            test = (cur + " " + w).strip()
            if SMALL_FONT.size(test)[0] <= max_px:
                cur = test
            else:
                if cur:
                    out.append(cur)
                cur = w
        if cur:
            out.append(cur)
        return out

    def _build_text(self):
        text = [
            "Фермер, держи шпаргалку — и не теряй вилы!",
            "",
            "WASD — ходьба по ферме.",
            "1..4 — выбрать инструмент снизу.",
            "ЛКМ — действие по клетке.",
            "",
            "Q — квесты (забирай награды).",
            "I — инвентарь.",
            "M — карта фермы.",
            "",
            "Схема дня: вспахал → посадил → полил → выросло → собрал.",
            "Монеты: магазин/рынок + награды за квесты.",
            "Сон — кнопка внизу справа (чтобы наступил новый день).",
        ]
        wrapped = []
        max_w = (self.rect.width - 36) - 24
        for line in text:
            if not line:
                wrapped.append("")
            else:
                wrapped.extend(self._wrap(line, max_w))
        self.lines = wrapped

    def handle_event(self, event):
        if not self.visible:
            return False
        if event.type == pygame.MOUSEWHEEL:
            inner_h = (self.rect.height - 76)
            content_h = len(self.lines) * self.line_h
            max_scroll = max(0, content_h - (inner_h - 16))
            self.scroll -= event.y * 30
            self.scroll = max(0, min(self.scroll, max_scroll))
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self.handle_click(event.pos)
        return False

    def draw_content(self, screen):
        inner = pygame.Rect(
            self.rect.x + 18,
            self.rect.y + 58,
            self.rect.width - 36,
            self.rect.height - 76,
        )
        pygame.draw.rect(screen, (220, 220, 220), inner, border_radius=10)
        pygame.draw.rect(screen, (120, 110, 100), inner, 2, border_radius=10)
        old_clip = screen.get_clip()
        screen.set_clip(inner)
        x = inner.x + 12
        y = inner.y + 10 - self.scroll
        for line in self.lines:
            if line == "":
                y += 10
                continue
            if y > inner.bottom:
                break
            if y + self.line_h < inner.top:
                y += self.line_h
                continue
            screen.blit(SMALL_FONT.render(line, True, (20, 20, 20)), (x, y))
            y += self.line_h
        screen.set_clip(old_clip)
        content_h = len(self.lines) * self.line_h
        view_h = inner.height
        if content_h > view_h:
            bar_x = inner.right - 8
            bar_y = inner.top + 6
            bar_w = 4
            bar_h = inner.height - 12
            pygame.draw.rect(screen, (150, 150, 150), (bar_x, bar_y, bar_w, bar_h))
            max_scroll = max(1, content_h - view_h)
            thumb_h = max(16, int(bar_h * (view_h / content_h)))
            thumb_y = int((self.scroll / max_scroll) * (bar_h - thumb_h)) + bar_y
            pygame.draw.rect(screen, (110, 110, 110), (bar_x, thumb_y, bar_w, thumb_h))

class StoragePanel(Panel):
    def __init__(self, x, y, w, h):
        super().__init__(x, y, w, h, "Склад")
        self.items = []

    def load_items(self, items):
        self.items = items or []

    def draw_content(self, screen):
        x = self.rect.x + 20
        y = self.rect.y + 60
        for it in self.items[:12]:
            name = it.get("name", "item")
            cnt = it.get("count", it.get("quantity", 0))
            txt = FONT.render(f"{name}: {cnt}", True, (255, 255, 255))
            screen.blit(txt, (x, y))
            y += 24

class ConfirmDialog:
    def __init__(self, w=520, h=220):
        self.visible = False
        self.rect = pygame.Rect(0, 0, w, h)
        self.message = ""
        self.on_yes = None
        self.on_no = None
        self.btn_yes = pygame.Rect(0, 0, 160, 46)
        self.btn_no = pygame.Rect(0, 0, 160, 46)

    def open(self, screen, message, on_yes=None, on_no=None):
        self.visible = True
        self.message = message
        self.on_yes = on_yes
        self.on_no = on_no
        self.rect.center = screen.get_rect().center
        self.btn_yes.midbottom = (self.rect.centerx - 90, self.rect.bottom - 20)
        self.btn_no.midbottom  = (self.rect.centerx + 90, self.rect.bottom - 20)

    def close(self):
        self.visible = False

    def draw(self, screen, font, small_font):
        if not self.visible:
            return
        overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        screen.blit(overlay, (0, 0))
        pygame.draw.rect(screen, (230, 220, 210), self.rect, border_radius=12)
        pygame.draw.rect(screen, (80, 60, 40), self.rect, 4, border_radius=12)
        title = font.render("Энергия закончилась", True, (60, 40, 20))
        screen.blit(title, (self.rect.centerx - title.get_width() // 2, self.rect.y + 18))
        msg = small_font.render(self.message, True, (40, 40, 40))
        screen.blit(msg, (self.rect.centerx - msg.get_width() // 2, self.rect.y + 80))
        pygame.draw.rect(screen, (70, 140, 70), self.btn_yes, border_radius=10)
        pygame.draw.rect(screen, (160, 80, 80), self.btn_no, border_radius=10)
        y = small_font.render("Завершить день", True, (255, 255, 255))
        n = small_font.render("Отмена", True, (255, 255, 255))
        screen.blit(y, (self.btn_yes.centerx - y.get_width() // 2, self.btn_yes.centery - y.get_height() // 2))
        screen.blit(n, (self.btn_no.centerx - n.get_width() // 2, self.btn_no.centery - n.get_height() // 2))

    def handle_click(self, pos):
        if not self.visible:
            return False
        if self.btn_yes.collidepoint(pos):
            cb = self.on_yes
            self.close()
            if cb:
                cb()
            return True
        if self.btn_no.collidepoint(pos):
            cb = self.on_no
            self.close()
            if cb:
                cb()
            return True
        return True

class Interface:
    def __init__(self, screen, set_tool_func):
        self.screen = screen
        self.panels = {}
        self.buttons = []
        self.tool_buttons = []
        self.set_tool_func = set_tool_func
        self.current_tool_name = "PLOW"
        self.on_quit = None
        self.on_sleep = None
        self.on_open_quests = None
        self.on_claim_quest_cb = None
        self.hover_info = None
        self.hover_pos = (0, 0)
        self.day = 1
        self.money = 0
        self.energy = 0
        self.season = 1
        self.weather = 1
        self.toast_message = ""
        self.toast_timer = 0
        self.tool_display_names = {
            "PLOW": "Мотыга",
            "SEED": "Семена",
            "WATER": "Лейка",
            "HARVEST": "Серп",
            "NONE": "Нет",
        }
        self.confirm = ConfirmDialog()

    def toast(self, message: str, seconds: float = 2.0):
        try:
            self.toast_message = str(message)
        except Exception:
            self.toast_message = "..."
        try:
            self.toast_timer = float(seconds)
        except Exception:
            self.toast_timer = 2.0

    def draw_toast(self, screen):
        if self.toast_timer > 0 and self.toast_message:
            surf = FONT.render(self.toast_message, True, WHITE)
            bg_rect = surf.get_rect(centerx=screen.get_width() // 2, y=screen.get_height() - 70)
            bg_rect.inflate_ip(20, 10)
            pygame.draw.rect(screen, (80, 60, 40), bg_rect, border_radius=5)
            screen.blit(surf, (bg_rect.x + 10, bg_rect.y + 5))

    def select_tool(self, tool_name):
        if self.current_tool_name == tool_name:
            self.current_tool_name = "NONE"
            for btn in self.tool_buttons:
                btn.set_selected(False)
            if self.set_tool_func:
                self.set_tool_func("NONE")
            return
        if tool_name in (None, "NONE"):
            self.current_tool_name = "NONE"
            for btn in self.tool_buttons:
                btn.set_selected(False)
            if self.set_tool_func:
                self.set_tool_func("NONE")
            return
        self.current_tool_name = tool_name
        if self.set_tool_func:
            self.set_tool_func(tool_name)
        for btn in self.tool_buttons:
            btn.set_selected(btn.tool_name == tool_name)

    def set_tool_visual(self, tool_name: str):
        self.current_tool_name = tool_name
        for btn in self.tool_buttons:
            btn.set_selected(btn.tool_name == tool_name)

    def set_hover_info(self, info: dict, mouse_pos=None, *args, **kwargs):
        if mouse_pos is None and args:
            mouse_pos = args[0]
        self.hover_info = info
        if mouse_pos:
            self.hover_pos = mouse_pos

    def draw_tooltip(self, screen):
        if not self.hover_info:
            return
        info = self.hover_info
        lines = []
        if "x" in info and "y" in info:
            lines.append(f"Тайл: {info['x']},{info['y']}")
        if info.get("building"):
            lines.append(f"Постройка: {info['building']}")
        if info.get("crop_name"):
            lines.append(f"Растение: {info['crop_name']}")
            if "stage" in info:
                lines.append(f"Стадия: {info['stage']}")
        if info.get("tile_state"):
            lines.append(f"Земля: {info['tile_state']}")
        if not lines:
            return
        mx, my = self.hover_pos
        font = pygame.font.Font(None, 20)
        padding = 6
        lines = lines[:4]
        rendered = [font.render(str(l), True, (255, 255, 255)) for l in lines]
        w = max(s.get_width() for s in rendered) + padding * 2
        h = sum(s.get_height() for s in rendered) + padding * 2
        x = min(mx + 16, screen.get_width() - w - 10)
        y = min(my + 16, screen.get_height() - h - 10)
        rect = pygame.Rect(x, y, w, h)
        pygame.draw.rect(screen, (0, 0, 0), rect, border_radius=8)
        pygame.draw.rect(screen, (255, 255, 255), rect, 2, border_radius=8)
        yy = y + padding
        for s in rendered:
            screen.blit(s, (x + padding, yy))
            yy += s.get_height()

    def _toggle(self, name: str):
        p = self.panels.get(name)
        if not p:
            return
        if p.visible:
            p.hide()
            return
        for pp in self.panels.values():
            pp.hide()
        p.show()

    def open_panel(self, name: str):
        self._toggle(name)

    def close_all_panels(self):
        for p in self.panels.values():
            try:
                p.hide()
            except Exception:
                pass

    def is_panel_open(self) -> bool:
        return any(getattr(p, "visible", False) for p in self.panels.values())

    def open_map(self):
        self._toggle("map")

    def open_inventory(self):
        self._toggle("inventory")

    def open_shop(self):
        cb = getattr(self, "on_open_shop", None)
        if cb:
            try:
                cb()
            except Exception as e:
                print("[SHOP] on_open_shop error:", e)
        self._toggle("shop")

    def open_help(self):
        self._toggle("help")

    def open_quests(self):
        cb = getattr(self, "on_open_quests", None)
        if cb:
            try:
                cb()
            except Exception as e:
                print("[UI] open_quests error:", e)
                self.toast("Ошибка открытия квестов")
        qp = self.panels.get("quests")
        if qp and hasattr(qp, "quest_scroll"):
            qp.quest_scroll = 0
        self._toggle("quests")

    def setup_ui(self):
        w, h = self.screen.get_size()
        pw, ph = 600, 400
        px, py = (w - pw) // 2, (h - ph) // 2
        icons = ["map_icon.png", "quests_icon.png", "inventory_icon.png", "shop_icon.png", "help_icon.png"]
        funcs = [self.open_map, self.open_quests, self.open_inventory, self.open_shop, self.open_help]
        for i in range(len(icons)):
            path = os.path.join("sprites/ui", icons[i])
            btn = Button(20 + i * 60, 10, (50, 50), path, funcs[i])
            self.buttons.append(btn)
        exit_path = os.path.join("sprites/ui", "exit_icon.png")
        btn = Button(w - 70, 10, (50, 50), exit_path, lambda: self.on_quit() if self.on_quit else None)
        self.buttons.append(btn)
        self.panels["map"] = MapPanel(px, py, pw, ph)
        self.panels["quests"] = QuestPanel(px, py, pw, ph)
        self.panels["inventory"] = InventoryPanel(px, py, pw, ph)
        self.panels["shop"] = ShopPanel(px, py, pw, ph)
        self.panels["help"] = HelpPanel(px, py, pw, ph)
        self.panels["storage"] = StoragePanel(px, py, pw, ph)
        self.panels["craft"] = CraftPanel(px, py, pw, ph, on_craft=None)
        tool_icons = ["hoe_tool.png", "seed_tool.png", "water_tool.png", "harvest_tool.png"]
        tool_names = ["PLOW", "SEED", "WATER", "HARVEST"]
        for i, (icon, name) in enumerate(zip(tool_icons, tool_names)):
            path = os.path.join("sprites/ui", icon)
            btn_x = w // 2 - (len(tool_icons) * 60) // 2 + i * 60
            btn_y = h - 60
            def tool_action(tool_name=name):
                self.select_tool(tool_name)
            btn = Button(btn_x, btn_y, (50, 50), path, tool_action, is_tool=True, tool_name=name)
            self.tool_buttons.append(btn)
        sleep_path = os.path.join("sprites/ui", "sleep_icon.png")
        first_x = w // 2 - (len(tool_icons) * 60) // 2
        sleep_x = first_x + len(tool_icons) * 60 + 10
        sleep_btn = Button(
            sleep_x, h - 60, (50, 50),
            sleep_path,
            lambda: self.on_sleep() if self.on_sleep else None,
            is_tool=False,
            tool_name="SLEEP",
        )
        self.tool_buttons.append(sleep_btn)
        self.select_tool("PLOW")

    def load_seed_inventory(self, seed_list):
        self.seed_inventory = seed_list or []
        p = self.panels.get("inventory")
        if p and isinstance(p, InventoryPanel):
            p.load_seed_inventory(seed_list)
        else:
            print("[UI WARNING] InventoryPanel not correctly initialized.")

    def load_quests(self, quests):
        p = self.panels.get("quests")
        if p and isinstance(p, QuestPanel):
            p.quests = quests or []
        else:
            print("[UI WARNING] QuestPanel not correctly initialized.")

    def set_quests(self, quests):
        self.load_quests(quests)

    def update_data(self, day=None, money=None, energy=None, tool=None, season=None, weather=None, **kwargs):
        if day is not None: self.day = day
        if money is not None: self.money = money
        if energy is not None: self.energy = energy
        if tool is not None: self.current_tool_name = tool
        if season is not None: self.season = season
        if weather is not None: self.weather = weather
        try:
            if money is not None and 'shop' in self.panels:
                self.panels['shop'].set_player_money(self.money)
        except Exception:
            pass

    def update(self, dt: float):
        if self.toast_timer > 0:
            self.toast_timer -= dt
            if self.toast_timer <= 0:
                self.toast_timer = 0
                self.toast_message = ""

    def draw_hud(self, screen):
        tool_display_name = self.tool_display_names.get(self.current_tool_name, "Неизвестно")
        info = f"День {self.day} | {self.season}/{self.weather} | ${int(self.money)} | Энергия {self.energy} | Инстр.: {tool_display_name}"
        txt = FONT.render(info, True, WHITE)
        hud_width = txt.get_width() + 40
        top_bar_h = 10 + 50
        hud_h = 28
        hud_rect = pygame.Rect(screen.get_width() - hud_width - 10, top_bar_h + 6, hud_width, hud_h)
        pygame.draw.rect(screen, (0, 0, 0, 120), hud_rect, border_radius=6)
        screen.blit(txt, (hud_rect.x + 10, hud_rect.y + 4))

    def draw(self, screen):
        for b in self.buttons:
            screen.blit(b.image, b.rect)
        for b in self.tool_buttons:
            screen.blit(b.image, b.rect)
        self.draw_hud(screen)
        for p in self.panels.values():
            p.draw(screen)
        self.draw_toast(screen)
        self.draw_tooltip(screen)
        self.confirm.draw(screen, FONT, SMALL_FONT)

    def handle_events(self, event):
        if event is None:
            return False
        if self.confirm.visible:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                return self.confirm.handle_click(event.pos)
            return True
        for p in reversed(list(self.panels.values())):
            if not getattr(p, "visible", False):
                continue
            if event.type == pygame.MOUSEWHEEL and hasattr(p, "handle_event"):
                return bool(p.handle_event(event))
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if p.rect.collidepoint(event.pos):
                    if hasattr(p, "handle_event"):
                        return bool(p.handle_event(event))
                    return bool(p.handle_click(event.pos))
                else:
                    p.hide()
                    return True
            if event.type == pygame.KEYDOWN and hasattr(p, "handle_event"):
                if p.handle_event(event):
                    return True
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEWHEEL, pygame.KEYDOWN):
                return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            for btn in reversed(self.buttons + self.tool_buttons):
                if btn.handle_click(pos):
                    return True
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_i:
                self.open_inventory(); return True
            if event.key == pygame.K_m:
                self.open_map(); return True
            if event.key == pygame.K_q:
                self.open_quests(); return True
            if event.key == pygame.K_h:
                self.open_help(); return True
        return False

    def close_all_panels(self):
        for p in self.panels.values():
            p.hide()

    def on_claim_quest(self, user_quest_id):
        if self.on_claim_quest_cb:
            self.on_claim_quest_cb(user_quest_id)

    def is_panel_open(self) -> bool:
        try:
            for p in self.panels.values():
                if getattr(p, "visible", False):
                    return True
        except Exception:
            pass
        return False

class CraftPanel(Panel):
    def __init__(self, x, y, w, h, on_craft):
        super().__init__(x, y, w, h, "Крафт")
        self.recipes = []
        self.on_craft = on_craft
        self.items = []

    def load_recipes(self, recipes):
        self.recipes = recipes
        self.items.clear()
        y = self.rect.y + 80
        for r in recipes:
            rect = pygame.Rect(self.rect.x + 40, y, 260, 56)
            self.items.append((rect, r["id"], r["name"]))
            y += 66

    def draw_content(self, screen):
        for rect, rid, name in self.items:
            pygame.draw.rect(screen, (120, 80, 40), rect, border_radius=8)
            pygame.draw.rect(screen, (0, 0, 0), rect, 2, border_radius=8)
            txt = FONT.render(name, True, (255, 255, 255))
            screen.blit(txt, (rect.x + 16, rect.y + 14))

    def handle_click(self, pos):
        if not self.visible:
            return False
        if self.close_rect.collidepoint(pos):
            self.hide()
            return True
        for rect, rid, name in getattr(self, "items", []):
            if rect.collidepoint(pos):
                if self.on_craft:
                    self.on_craft(int(rid))
                return True
        if self.rect.collidepoint(pos):
            return True
        self.hide()
        return True