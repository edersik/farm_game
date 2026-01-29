import pygame
import sys
import os
import atexit
from db import Database
from game import Game

pygame.init()

SCREEN_W = 1280
SCREEN_H = 720

BG = pygame.image.load("sprites/menu/menu_background.png")
BG = pygame.transform.scale(BG, (SCREEN_W, SCREEN_H))

CLOUDS = pygame.image.load("sprites/menu/menu_clouds.png")
BUTTONS = pygame.image.load("sprites/menu/menu_buttons.png")
BACK_BTN = pygame.image.load("sprites/menu/menu_back_button.png")
PANEL = pygame.image.load("sprites/menu/menu_panel.png")
AVATAR = pygame.image.load("sprites/menu/top_avatar.png")
MEDALS = pygame.image.load("sprites/menu/top_medals.png")

LOCK_CLOSED = pygame.image.load("sprites/ui/lock_closed.png")
LOCK_OPEN = pygame.image.load("sprites/ui/lock_open.png")
LOCK_CLOSED = pygame.transform.scale(LOCK_CLOSED, (38, 38))
LOCK_OPEN = pygame.transform.scale(LOCK_OPEN, (38, 38))

FONT = pygame.font.Font("sprites/ui/pixel_font.ttf", 24)
FONT_BIG = pygame.font.Font("sprites/ui/pixel_font.ttf", 36)
FONT_SMALL = pygame.font.Font("sprites/ui/pixel_font.ttf", 20)

BTN_W, BTN_H = 300, 60
BACK_W, BACK_H = 150, 50


def get_scale(p):
    return 0.92 + p * 0.08

def draw_fancy_frame(screen, rect, radius=12):
    # тень
    shadow = rect.move(6, 6)
    pygame.draw.rect(screen, (0, 0, 0, 70), shadow, border_radius=radius)

    # внешняя рамка (тёмная)
    pygame.draw.rect(screen, (45, 32, 18), rect, border_radius=radius)

    # толстая обводка (дерево/бронза)
    pygame.draw.rect(screen, (120, 90, 55), rect, 6, border_radius=radius)

    # внутренняя кайма (светлая)
    inner1 = rect.inflate(-14, -14)
    pygame.draw.rect(screen, (190, 155, 110), inner1, 3, border_radius=max(0, radius-6))

    # внутренняя тёмная линия (контраст)
    inner2 = rect.inflate(-22, -22)
    pygame.draw.rect(screen, (60, 45, 30), inner2, 2, border_radius=max(0, radius-8))

    # блик сверху (тонкая линия)
    top_line = pygame.Rect(inner1.left + 8, inner1.top + 6, inner1.width - 16, 2)
    pygame.draw.rect(screen, (230, 210, 170), top_line, border_radius=1)



class SpriteButton:
    def __init__(self, x, y, row):
        self.rect = pygame.Rect(x, y, BTN_W, BTN_H)
        self.row = row

    def draw(self, screen, hover=False, selected=False):
        frame = 1 if hover or selected else 0
        screen.blit(
            BUTTONS,
            self.rect.topleft,
            pygame.Rect(frame * BTN_W, self.row * BTN_H, BTN_W, BTN_H)
        )

    def is_hover(self, pos):
        return self.rect.collidepoint(pos)


class BackButton:
    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, BACK_W, BACK_H)

    def draw(self, screen, hover=False):
        frame = 1 if hover else 0
        screen.blit(
            BACK_BTN,
            self.rect.topleft,
            pygame.Rect(frame * BACK_W, 0, BACK_W, BACK_H)
        )

    def is_hover(self, pos):
        return self.rect.collidepoint(pos)


class PasswordToggle:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.state = False
        self.rect = pygame.Rect(x, y, 38, 38)

    def draw(self, screen):
        icon = LOCK_OPEN if self.state else LOCK_CLOSED
        screen.blit(icon, (self.x, self.y))

    def toggle(self):
        self.state = not self.state

    def is_hover(self, pos):
        return self.rect.collidepoint(pos)


class InputBox:
    def __init__(self, x, y, w, text="", password=False):
        self.rect = pygame.Rect(x, y, w, 50)
        self.text = text
        self.active = False
        self.password = password

    def draw(self, screen):
        pygame.draw.rect(screen, (50, 35, 15), self.rect)
        border = (255, 180, 160) if self.active else (160, 140, 120)
        pygame.draw.rect(screen, border, self.rect, 2)

        visible = "*" * len(self.text) if self.password else self.text
        screen.blit(FONT.render(visible, True, (255, 240, 220)),
                     (self.rect.x + 10, self.rect.y + 12))

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.active = self.rect.collidepoint(event.pos)

        if self.active and event.type == pygame.KEYDOWN:

            if event.key == pygame.K_TAB:
                return "TAB"

            if event.key == pygame.K_RETURN:
                return "ENTER"

            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
                return None

            limit = 12 if not self.password else 20
            if len(self.text) < limit and event.unicode.isprintable():
                self.text += event.unicode

        return None


class Menu:
    def __init__(self):
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        pygame.display.set_caption("Farm Game — Меню")

        self.db = Database()

        cx = SCREEN_W // 2 - BTN_W // 2
        self.btns = [
            SpriteButton(cx, 280, 0),
            SpriteButton(cx, 360, 1),
            SpriteButton(cx, 440, 2),
            SpriteButton(cx, 520, 3)
        ]
        self.menu_index = 0

        self.username = InputBox(SCREEN_W // 2 - 250, 320, 500)
        self.password = InputBox(SCREEN_W // 2 - 250, 380, 500, password=True)

        self.pass_toggle = PasswordToggle(
            self.password.rect.right + 10,
            self.password.rect.y + 6
        )

        self.message = ""
        self.success_timer = 0
        self.last_submit_ms = 0

        self.state = "MAIN"
        self.back_btn = BackButton(60, 60)

        self.panel_rect = pygame.Rect(SCREEN_W // 2 - 410,
                                      SCREEN_H // 2 - 260, 820, 520)
        self.anim_t = 1
        self.animating = False

        self.cloud_offset = 0

    def _update_all_ratings(self):
        try:
            cur = self.db.conn.cursor()
            cur.execute("SELECT farm_id FROM farms")
            farm_ids = [r[0] for r in cur.fetchall()]
            for fid in farm_ids:
                try:
                    cur.callproc("farm_game.update_rating", [int(fid)])
                except Exception:
                    pass
            try:
                self.db.conn.commit()
            except Exception:
                pass
        except Exception as e:
            print("[TOP RATING UPDATE ERROR]", e)

    def start_animation(self):
        self.animating = True
        self.anim_t = 0

    def _update_top_ratings(self):
        try:
            cur = self.db.conn.cursor()
            cur.execute("SELECT farm_id FROM farms")
            farm_ids = [int(r[0]) for r in cur.fetchall()]

            for fid in farm_ids:
                try:
                    cur.callproc("farm_game.update_rating", [fid])
                except Exception:
                    pass

            try:
                self.db.conn.commit()
            except Exception:
                pass

        except Exception as e:
            print("[TOP] update_rating failed:", e)

    def _session_lock_path(self, user_id: int) -> str:
        base = getattr(
            sys,
            '_MEIPASS',
            os.getcwd()
        )

        return os.path.join(base, f"session_{int(user_id)}.lock")

    def _acquire_session_lock(self, user_id: int) -> bool:
        path = self._session_lock_path(user_id)
        try:
            if os.path.exists(path):
                return False
            with open(path, "w", encoding="utf-8") as f:
                f.write(str(int(user_id)))
            atexit.register(lambda: self._release_session_lock(user_id))
            return True
        except Exception:
            return True

    def _release_session_lock(self, user_id: int):
        path = self._session_lock_path(user_id)
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass

    def draw_background(self):
        self.screen.blit(BG, (0, 0))
        self.cloud_offset = (self.cloud_offset - 0.4) % SCREEN_W
        for i in range(3):
            self.screen.blit(CLOUDS, (self.cloud_offset + i * 400, 55))

    def draw_panel(self, title):
        px, py = self.panel_rect.topleft

        if self.animating:
            self.anim_t = min(1, self.anim_t + 0.08)
            scale = get_scale(self.anim_t)
            base_w, base_h = self.panel_rect.size
            w, h = int(base_w * scale), int(base_h * scale)
            surf = pygame.transform.smoothscale(PANEL, (w, h))

            x = self.panel_rect.centerx - w // 2
            y = self.panel_rect.centery - h // 2

            self.screen.blit(surf, (x, y))
            top = y
        else:
            surf = pygame.transform.smoothscale(PANEL, self.panel_rect.size)
            self.screen.blit(surf, (px, py))
            top = py

        # красивая рамка поверх панельки
        draw_fancy_frame(self.screen, pygame.Rect(px, top, self.panel_rect.width, self.panel_rect.height), radius=16)
        title_surf = FONT_BIG.render(title, True, (255, 240, 200))
        self.screen.blit(title_surf, (SCREEN_W // 2 - title_surf.get_width() // 2, top + 35))

        return px, py, top

    def draw_main(self):
        self.draw_background()
        mx, my = pygame.mouse.get_pos()
        for i, btn in enumerate(self.btns):
            btn.draw(self.screen, hover=btn.is_hover((mx, my)), selected=(i == self.menu_index))

    def _draw_auth(self, title):
        self.draw_background()
        px, py, top = self.draw_panel(title)

        self.username.draw(self.screen)
        self.password.draw(self.screen)
        self.pass_toggle.draw(self.screen)

        self.password.password = not self.pass_toggle.state

        if self.message:
            msg = FONT_SMALL.render(self.message, True, (255, 150, 150))
            self.screen.blit(msg, (SCREEN_W // 2 - msg.get_width() // 2, top + 290))

        ok = SpriteButton(SCREEN_W // 2 - BTN_W // 2, top + 340, 0 if title == "Вход" else 1)
        ok.draw(self.screen)
        self.ok_button = ok

        self.back_btn.draw(self.screen, self.back_btn.is_hover(pygame.mouse.get_pos()))

    def draw_login(self): self._draw_auth("Вход")
    def draw_register(self): self._draw_auth("Регистрация")

    def draw_top(self):
        self.draw_background()
        px, py, top = self.draw_panel("Топ фермеров")

        inner = pygame.Rect(
            px + 25,
            top + 75,
            self.panel_rect.width - 35,
            self.panel_rect.height - 120
        )
        pygame.draw.rect(self.screen, (35, 28, 20), inner, border_radius=10)
        pygame.draw.rect(self.screen, (120, 95, 70), inner, 3, border_radius=10)
        pygame.draw.rect(self.screen, (70, 55, 40), inner.inflate(-8, -8), 2, border_radius=8)

        font_name = pygame.font.Font("sprites/ui/pixel_font.ttf", 22)
        font_rating = pygame.font.Font("sprites/ui/pixel_font.ttf", 22)

        content_left = inner.left + 90
        content_right = inner.right - 60

        rating_right = content_right - 40
        medal_x = inner.right - 40

        cur = self.db.conn.cursor()
        cur.execute("""
    SELECT u.username, NVL(f.rating,0) AS rating
    FROM users u
    JOIN farms f ON f.user_id = u.user_id
    ORDER BY NVL(f.rating,0) DESC
    FETCH FIRST 10 ROWS ONLY
    """)

        y = top + 88
        rank = 1

        hdr = pygame.font.Font("sprites/ui/pixel_font.ttf", 18)
        self.screen.blit(hdr.render("Фермер", True, (220, 210, 190)), (content_left, y - 28))
        rt = hdr.render("Рейтинг", True, (220, 210, 190))
        self.screen.blit(rt, (rating_right - rt.get_width(), y - 28))

        def fit_text(s: str, font, max_w: int) -> str:
            if font.size(s)[0] <= max_w:
                return s
            ell = "…"
            s = s.strip()
            while s and font.size(s + ell)[0] > max_w:
                s = s[:-1]
            return (s + ell) if s else ell

        for username, rating in cur.fetchall():
            self.screen.blit(AVATAR, (px + 70, y))

            pygame.draw.line(
                self.screen, (70, 55, 45),
                (inner.left + 20, y + 42),
                (inner.right - 20, y + 42),
                1
            )

            name_str = fit_text(f"{rank}. {username}", font_name, max_w=320)
            name_surf = font_name.render(name_str, True, (255, 240, 220))
            self.screen.blit(name_surf, (content_left, y + 10))

            score = int(round(float(rating)))
            score_surf = font_rating.render(str(score), True, (255, 220, 90))
            self.screen.blit(score_surf, (rating_right - score_surf.get_width(), y + 10))

            if rank <= 3:
                mr = pygame.Rect((rank - 1) * 48, 0, 48, 48)
                self.screen.blit(MEDALS, (medal_x, y), mr)

            y += 45
            rank += 1

        self.back_btn.draw(self.screen, self.back_btn.is_hover(pygame.mouse.get_pos()))

    def validate_login(self):
        u = self.username.text.strip()
        p = self.password.text

        now = pygame.time.get_ticks()
        if now - self.last_submit_ms < 600:
            return
        self.last_submit_ms = now

        if not u:
            self.message = "Фермер, нужно имя!"
            return
        if not p:
            self.message = "Эй, пароль не забыли?"
            return

        user_id = self.db.login_user(u, p)

        if user_id is None:
            self.message = "Имя фермера или пароль неправильный!"
            return

        self.message = "Добро пожаловать на ферму!"
        self.success_timer = 30
        self.start_game(user_id)

    def validate_register(self):
        u = self.username.text.strip()
        p = self.password.text

        now = pygame.time.get_ticks()
        if now - self.last_submit_ms < 600:
            return
        self.last_submit_ms = now

        if not u:
            self.message = "Фермер, придумай имя!"
            return
        if not p:
            self.message = "Пароль тоже нужен!"
            return
        if self.db.user_exists(u):
            self.message = "Этот фермер уже существует! Попробуй другое имя или нажми Вход."
            return


        try:
            uid = self.db.register_user(u, p)
            if not uid:
                self.message = "Не удалось создать аккаунт."
                return

            self.message = "Аккаунт создан! Добро пожаловать на ферму!"
            self.success_timer = 30
            self.start_game(uid)

        except Exception as e:
            self.message = str(e)[:80]
            import traceback
            traceback.print_exc()
            self.state = "REGISTER"

    def get_username(self, user_id):
        try:
            cur = self.db.conn.cursor()
            cur.execute("SELECT username FROM users WHERE user_id = :1", [user_id])
            row = cur.fetchone()
            return row[0] if row else "Неизвестный фермер"
        except Exception as e:
            print(f"[ERROR get_username] {e}")
            return "Неизвестный фермер"

    def start_game(self, user_id):
        try:
            if not self._acquire_session_lock(user_id):
                self.state = "LOGIN"
                self.message = "Эта ферма уже запущена в другом окне!"
                return

            username = self.get_username(user_id) 

            Game(self.screen, username, self.db).run(user_id)
            self._release_session_lock(user_id)
            self.state = "MAIN"
            self.message = ""
        except Exception as e:
            self._release_session_lock(user_id)
            print(f"CRITICAL ERROR: {e}") 
            import traceback
            traceback.print_exc()
            self.state = "LOGIN"
            self.message = str(e)

    def exit_game(self):
        sys.exit()

    def run(self):
        clock = pygame.time.Clock()
        self.running = True

        while self.running:
            clock.tick(60)
            mx, my = pygame.mouse.get_pos()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                    pygame.quit()
                    return

                if self.state == "MAIN" and event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_UP:
                        self.menu_index = (self.menu_index - 1) % 4
                    elif event.key == pygame.K_DOWN:
                        self.menu_index = (self.menu_index + 1) % 4
                    elif event.key == pygame.K_RETURN:
                        if self.menu_index == 0:
                            self.state = "LOGIN"; self.start_animation()
                        elif self.menu_index == 1:
                            self.state = "REGISTER"; self.start_animation()
                        elif self.menu_index == 2:
                            self._update_top_ratings()
                            self.state = "TOP"; self.start_animation()
                        elif self.menu_index == 3:
                            self.exit_game()

                if self.state in ("LOGIN", "REGISTER"):

                    result_u = self.username.handle(event)
                    result_p = self.password.handle(event)

                    if result_u == "TAB" or result_p == "TAB":
                        if self.username.active:
                            self.username.active = False
                            self.password.active = True
                        else:
                            self.username.active = True
                            self.password.active = False

                    if result_u == "ENTER" or result_p == "ENTER":
                        if self.state == "LOGIN":
                            self.validate_login()
                        else:
                            self.validate_register()

                    if event.type == pygame.KEYDOWN:

                        if event.key == pygame.K_ESCAPE:
                            self.state = "MAIN"
                            self.username.text = ""
                            self.password.text = ""
                            self.message = ""

                        elif event.key == pygame.K_UP:
                            self.username.active = True
                            self.password.active = False

                        elif event.key == pygame.K_DOWN:
                            self.username.active = False
                            self.password.active = True

                        elif event.key == pygame.K_RIGHT:
                            self.pass_toggle.toggle()

                if self.state == "TOP" and event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                        self.state = "MAIN"

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:

                    if self.state == "MAIN":
                        for i, btn in enumerate(self.btns):
                            if btn.is_hover((mx, my)):
                                self.menu_index = i

                        if self.menu_index == 0 and self.btns[0].is_hover((mx, my)):
                            self.state = "LOGIN"; self.start_animation()
                        elif self.menu_index == 1 and self.btns[1].is_hover((mx, my)):
                            self.state = "REGISTER"; self.start_animation()
                        elif self.menu_index == 2 and self.btns[2].is_hover((mx, my)):
                            self._update_top_ratings()
                            self.state = "TOP"; self.start_animation()
                        elif self.menu_index == 3 and self.btns[3].is_hover((mx, my)):
                            self.exit_game()

                    elif self.state in ("LOGIN", "REGISTER"):

                        if self.pass_toggle.is_hover((mx, my)):
                            self.pass_toggle.toggle()

                        if self.ok_button.is_hover((mx, my)):
                            if self.state == "LOGIN":
                                self.validate_login()
                            else:
                                self.validate_register()

                        if self.back_btn.is_hover((mx, my)):
                            self.state = "MAIN"
                            self.username.text = ""
                            self.password.text = ""
                            self.message = ""

                    elif self.state == "TOP":
                        if self.back_btn.is_hover((mx, my)):
                            self.state = "MAIN"

                match self.state:
                    case "MAIN": self.draw_main()
                    case "LOGIN": self.draw_login()
                    case "REGISTER": self.draw_register()
                    case "TOP": self.draw_top()

                if self.success_timer > 0:
                    self.success_timer -= 1
                    overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
                    overlay.fill((20, 200, 20, 80))
                    self.screen.blit(overlay, (0, 0))

                pygame.display.flip()


if __name__ == "__main__":
    Menu().run()