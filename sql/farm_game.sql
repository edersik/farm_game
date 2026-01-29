CREATE OR REPLACE PACKAGE farm_game AS

  ------------------------------------------------------------------
  -- 1. Пользователь / ферма
  ------------------------------------------------------------------
  FUNCTION create_user(
    p_username VARCHAR2,
    p_password VARCHAR2
  ) RETURN NUMBER;

  FUNCTION create_user_and_farm(
    p_username VARCHAR2,
    p_password VARCHAR2
  ) RETURN NUMBER;

  PROCEDURE create_farm(
    p_user_id    NUMBER,
    p_farm_name  VARCHAR2,
    p_farm_id    OUT NUMBER
  );

  FUNCTION get_farm_id_by_session(
    p_session_id NUMBER
  ) RETURN NUMBER;

  PROCEDURE init_farm(p_farm_id NUMBER);

  ------------------------------------------------------------------
  -- 2. Сессии
  ------------------------------------------------------------------
  PROCEDURE start_session(
    p_user_id    NUMBER,
    p_session_id OUT NUMBER
  );

  PROCEDURE end_session(
    p_session_id NUMBER
  );

  PROCEDURE tick_session(
    p_session_id NUMBER
  );

  PROCEDURE close_active_session(p_user_id IN NUMBER);

  FUNCTION get_today_weather(
    p_session_id NUMBER
  ) RETURN NUMBER;

  FUNCTION is_rainy_day(
    p_session_id NUMBER
  ) RETURN BOOLEAN;

  FUNCTION sleep_day(
    p_session_id NUMBER
  ) RETURN VARCHAR2;

  ------------------------------------------------------------------
  -- 3. Инвентарь и объекты
  ------------------------------------------------------------------
  FUNCTION get_object_id(
    p_name VARCHAR2
  ) RETURN NUMBER;

  PROCEDURE place_multi_tile_object(
    p_farm_id     NUMBER,
    p_object_name VARCHAR2,
    p_x_start     NUMBER,
    p_y_start     NUMBER,
    p_width       NUMBER,
    p_height      NUMBER
  );

  PROCEDURE add_to_inventory(
    p_farm_id  NUMBER,
    p_obj_name VARCHAR2,
    p_qty      NUMBER
  );
  
    PROCEDURE add_to_inventory(
    p_farm_id   NUMBER,
    p_object_id NUMBER,
    p_qty       NUMBER
  );


  PROCEDURE remove_from_inventory(
    p_farm_id  NUMBER,
    p_obj_name VARCHAR2,
    p_qty      NUMBER
  );

  ------------------------------------------------------------------
  -- 4. Земля и растения
  ------------------------------------------------------------------
  FUNCTION plow_tile(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  FUNCTION plant_crop(
    p_session_id NUMBER,
    p_seed_object_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  FUNCTION water_tile(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  FUNCTION harvest_tile(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  FUNCTION apply_fertilizer(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  FUNCTION apply_drip_irrigation(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  ------------------------------------------------------------------
  -- 5. Животные
  ------------------------------------------------------------------
    FUNCTION buy_animal(
    p_session_id       NUMBER,
    p_animal_object_id NUMBER,
    p_x                NUMBER,
    p_y                NUMBER
  ) RETURN VARCHAR2;

  
  FUNCTION feed_animal(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  PROCEDURE collect_animal_product(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  );

  ------------------------------------------------------------------
  -- 6. Постройки и улучшения
  ------------------------------------------------------------------
  FUNCTION build_structure(
    p_session_id NUMBER,
    p_object_id  NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  FUNCTION upgrade_house(
    p_session_id NUMBER
  ) RETURN VARCHAR2;

  FUNCTION upgrade_building(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
  ) RETURN VARCHAR2;

  ------------------------------------------------------------------
  -- 7. Инструменты
  ------------------------------------------------------------------
  FUNCTION get_tool_level(
    p_farm_id NUMBER,
    p_tool_id NUMBER
  ) RETURN NUMBER;

  FUNCTION upgrade_tool(
    p_session_id NUMBER,
    p_tool_name  VARCHAR2
  ) RETURN VARCHAR2;

  PROCEDURE upgrade_tools(
    p_session_id NUMBER
  );

  ------------------------------------------------------------------
  -- 8. Крафт и рынок
  ------------------------------------------------------------------
  FUNCTION craft_item(
    p_session_id NUMBER,
    p_recipe_id  NUMBER
  ) RETURN VARCHAR2;

  FUNCTION buy_item(
    p_session_id NUMBER,
    p_object_id  NUMBER,
    p_qty        NUMBER
  ) RETURN VARCHAR2;

  FUNCTION sell_item(
    p_session_id NUMBER,
    p_object_id  NUMBER,
    p_qty        NUMBER
  ) RETURN VARCHAR2;

  ------------------------------------------------------------------
  -- 9. Дом / заказы / рейтинг
  ------------------------------------------------------------------
  FUNCTION get_house_level(
    p_farm_id NUMBER
  ) RETURN NUMBER;

  FUNCTION create_order(
    p_farm_id      NUMBER,
    p_object_id    NUMBER,
    p_qty          NUMBER,
    p_reward       NUMBER,
    p_deadline_day NUMBER
  ) RETURN VARCHAR2;

  FUNCTION complete_order(
    p_session_id NUMBER,
    p_order_id   NUMBER
  ) RETURN VARCHAR2;

  PROCEDURE generate_daily_orders(p_farm_id NUMBER);
  PROCEDURE check_expired_orders(p_session_id NUMBER);
    PROCEDURE update_rating(p_farm_id NUMBER);
  PROCEDURE recalc_rating(p_farm_id NUMBER);


  ------------------------------------------------------------------
  -- 10. Квесты
  ------------------------------------------------------------------
  PROCEDURE ensure_user_quests(p_user_id NUMBER);

  PROCEDURE progress_quest(
    p_user_id NUMBER,
    p_event   VARCHAR2
  );

  PROCEDURE get_user_quests(
    p_user_id NUMBER,
    p_rc      OUT SYS_REFCURSOR
  );

  FUNCTION claim_quest_reward(
    p_user_id       NUMBER,
    p_user_quest_id NUMBER
  ) RETURN VARCHAR2;
  
  FUNCTION find_spawn_near_building(
  p_farm_id NUMBER,
  p_building_id NUMBER
) RETURN VARCHAR2;


END farm_game;
/


CREATE OR REPLACE PACKAGE BODY farm_game AS

--------------------------------------------------------------------
-- Константы игрового мира
--------------------------------------------------------------------
c_day_length_minutes CONSTANT NUMBER := 12;
c_idle_timeout CONSTANT NUMBER := 30;
c_death_limit CONSTANT NUMBER := 2;

--------------------------------------------------------------------
-- Расход энергии
--------------------------------------------------------------------
--------------------------------------------------------------------
-- Потратить энергию с учётом погоды
--------------------------------------------------------------------
PROCEDURE spend_energy(
    p_session_id NUMBER,
    p_amount     NUMBER
)
IS
    v_cost NUMBER := p_amount;
    v_weather NUMBER;
BEGIN
    -- погода
    SELECT weather_id
      INTO v_weather
      FROM sessions
     WHERE session_id = p_session_id;

    -- жара увеличивает расход
    IF v_weather = 3 THEN
        v_cost := v_cost + 1;
    END IF;

    UPDATE farms f
       SET f.energy = f.energy - v_cost
     WHERE f.farm_id = (
           SELECT s.farm_id
             FROM sessions s
            WHERE s.session_id = p_session_id
     )
       AND f.energy >= v_cost;

    IF SQL%ROWCOUNT = 0 THEN
        RAISE_APPLICATION_ERROR(-20100, 'Недостаточно энергии');
    END IF;
END spend_energy;


--------------------------------------------------------------------
-- Создание пользователя
--------------------------------------------------------------------
FUNCTION create_user(p_username VARCHAR2, p_password VARCHAR2)
RETURN NUMBER
IS
    v_id NUMBER;
BEGIN
    SELECT seq_users.NEXTVAL INTO v_id FROM dual;

    INSERT INTO users(user_id, username, user_password, created_at)
    VALUES (v_id, p_username, p_password, SYSDATE);

    RETURN v_id;
END create_user;

-- =================================================================
-- ВСПОМОГАТЕЛЬНАЯ ПРОЦЕДУРА: РАЗМЕЩЕНИЕ МНОГОТАЙЛОВЫХ ОБЪЕКТОВ
-- =================================================================
PROCEDURE place_multi_tile_object(
    p_farm_id NUMBER,
    p_object_name VARCHAR2,
    p_x_start NUMBER,
    p_y_start NUMBER,
    p_width NUMBER,
    p_height NUMBER
)
IS
BEGIN
    -- главный тайл
    UPDATE farm_tiles
       SET state = 'OCCUPIED'
     WHERE farm_id = p_farm_id
       AND x = p_x_start
       AND y = p_y_start;

    -- части постройки
-- части постройки
FOR i IN p_x_start .. (p_x_start + p_width - 1) LOOP
  FOR j IN p_y_start .. (p_y_start + p_height - 1) LOOP
    IF i != p_x_start OR j != p_y_start THEN
      UPDATE farm_tiles
         SET state = 'OCCUPIED_PART'
       WHERE farm_id = p_farm_id
         AND x = i AND y = j;
    END IF;
  END LOOP;
END LOOP;

END place_multi_tile_object;


--------------------------------------------------------------------
-- 3. Создание фермы
--------------------------------------------------------------------
PROCEDURE create_farm(
    p_user_id    NUMBER,
    p_farm_name  VARCHAR2,
    p_farm_id    OUT NUMBER
)
IS
BEGIN
    -- Генерация farm_id (если у тебя другой sequence — скажи, заменю)
    SELECT seq_farms.NEXTVAL INTO p_farm_id FROM dual;

    INSERT INTO farms(
        farm_id, user_id, farm_name,
        coins, total_profit, storage_capacity,
        rating
    ) VALUES (
        p_farm_id, p_user_id, p_farm_name,
        500, 0, 100,
        0
    );

    -- Карта 40x40: EMPTY
 -- Карта 40x40: EMPTY
FOR i IN 1..40 LOOP
  FOR j IN 1..40 LOOP
    INSERT INTO farm_tiles(tile_id, farm_id, x, y, state)
    VALUES (farm_resources_seq.NEXTVAL, p_farm_id, i, j, 'EMPTY');
  END LOOP;
END LOOP;


    -- Стартовые постройки (если у тебя другие координаты по ТЗ — скажи)
    place_multi_tile_object(p_farm_id, 'Дом (ур.1)', 10, 10, 3, 3);
    place_multi_tile_object(p_farm_id, 'Сарай',       14, 10, 2, 2);
    place_multi_tile_object(p_farm_id, 'Колодец',      9, 14, 1, 1);

    -- Стартовые ресурсы (семена/деньги можно настроить)
    add_to_inventory(p_farm_id, 'Семена Моркови', 5);
    add_to_inventory(p_farm_id, 'Семена Картофеля', 5);
    add_to_inventory(p_farm_id, 'Семена Пшеницы', 5);
    add_to_inventory(p_farm_id, 'Компост', 3);

END create_farm;

--------------------------------------------------------------------
-- Создать пользователя + ферму
--------------------------------------------------------------------
FUNCTION create_user_and_farm(
    p_username VARCHAR2,
    p_password VARCHAR2
) RETURN NUMBER
IS
    v_user NUMBER;
    v_farm NUMBER;
BEGIN
    v_user := create_user(p_username, p_password);
    create_farm(v_user, p_username || '_farm', v_farm);

    init_farm(v_farm); -- ? ВОТ ЭТОГО НЕ ХВАТАЛО

    RETURN v_user;
END create_user_and_farm;


PROCEDURE init_farm(p_farm_id NUMBER) IS
  v_object_id  objects.object_id%TYPE;
  v_w          objects.width%TYPE;
  v_h          objects.height%TYPE;
BEGIN
  ------------------------------------------------------------------
  -- 1) Карта 40x40 тайлов (все EMPTY)
FOR x IN 1..40 LOOP
  FOR y IN 1..40 LOOP
    INSERT INTO farm_tiles (tile_id, farm_id, x, y, state)
    VALUES (farm_resources_seq.NEXTVAL, p_farm_id, x, y, 'EMPTY');
  END LOOP;
END LOOP;

  ------------------------------------------------------------------
  -- 2) Стартовые постройки (БЕЗ seq.NEXTVAL в SELECT)
  ------------------------------------------------------------------

  -- Дом
  SELECT o.object_id, o.width, o.height
    INTO v_object_id, v_w, v_h
    FROM objects o
   WHERE o.object_type = 'BUILDING'
     AND o.name LIKE 'Дом%'
     AND ROWNUM = 1;

  INSERT INTO farm_buildings (
      building_id, farm_id, object_id,
      x, y, width, height,
      building_level, placed_day
  )
  VALUES (
      farm_buildings_seq.NEXTVAL, p_farm_id, v_object_id,
      5, 5, v_w, v_h,
      1, 1
  );

  -- Сарай
  SELECT o.object_id, o.width, o.height
    INTO v_object_id, v_w, v_h
    FROM objects o
   WHERE o.object_type = 'BUILDING'
     AND o.name LIKE 'Сарай%'
     AND ROWNUM = 1;

  INSERT INTO farm_buildings (
      building_id, farm_id, object_id,
      x, y, width, height,
      building_level, placed_day
  )
  VALUES (
      farm_buildings_seq.NEXTVAL, p_farm_id, v_object_id,
      9, 5, v_w, v_h,
      1, 1
  );

  -- Колодец
  SELECT o.object_id, o.width, o.height
    INTO v_object_id, v_w, v_h
    FROM objects o
   WHERE o.object_type = 'BUILDING'
     AND o.name LIKE 'Колодец%'
     AND ROWNUM = 1;

  INSERT INTO farm_buildings (
      building_id, farm_id, object_id,
      x, y, width, height,
      building_level, placed_day
  )
  VALUES (
      farm_buildings_seq.NEXTVAL, p_farm_id, v_object_id,
      7, 8, v_w, v_h,
      1, 1
  );

  ------------------------------------------------------------------
  -- 3) “20 плиток под грядки” — прямоугольник 5x4 как PLOWED
  ------------------------------------------------------------------
FOR xx IN 15..19 LOOP
  FOR yy IN 10..13 LOOP
    UPDATE farm_tiles
       SET state = 'PLOWED'
     WHERE farm_id = p_farm_id AND x = xx AND y = yy;
  END LOOP;
END LOOP;

  
-- стартовые семена: используем реальные NAMES из objects (как в create_farm)
add_to_inventory(p_farm_id, 'Семена Пшеницы', 10);
add_to_inventory(p_farm_id, 'Семена Моркови', 10);
add_to_inventory(p_farm_id, 'Семена Картофеля', 10);


END init_farm;



--------------------------------------------------------------------
-- Получить farm_id по session_id
--------------------------------------------------------------------
FUNCTION get_farm_id_by_session(p_session_id NUMBER)
RETURN NUMBER
IS
    v_id NUMBER;
BEGIN
    SELECT farm_id INTO v_id
    FROM sessions
    WHERE session_id = p_session_id;

    RETURN v_id;
EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20020,'Сессия не существует.');
END get_farm_id_by_session;

--------------------------------------------------------------------
-- Запуск сессии
--------------------------------------------------------------------
PROCEDURE start_session(
    p_user_id       NUMBER,
    p_session_id    OUT NUMBER
)
IS
    v_farm          NUMBER;
    v_active        NUMBER;
    v_coins_start   NUMBER;
BEGIN
    -- 1) Проверка на активную сессию
    SELECT COUNT(*) INTO v_active
      FROM sessions
     WHERE user_id = p_user_id
       AND status = 'ACTIVE';

    IF v_active > 0 THEN
        RAISE_APPLICATION_ERROR(-20021, 'У вас уже есть активная сессия.');
    END IF;

    -- 2) Получение farm_id и coins_start
    BEGIN
        SELECT farm_id, coins
          INTO v_farm, v_coins_start
          FROM farms
         WHERE user_id = p_user_id;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20022, 'Ферма для пользователя не найдена.');
    END;

    -- 3) Создание сессии
    SELECT seq_sessions.NEXTVAL INTO p_session_id FROM dual;

    INSERT INTO sessions(
        session_id, user_id, farm_id,
        start_time, last_activity,
        current_day, season_id, weather_id,
        energy, status,
        coins_start
    ) VALUES (
        p_session_id, p_user_id, v_farm,
        SYSDATE, SYSDATE,
        1, 1, 1,
        100, 'ACTIVE',
        v_coins_start
    );

    -- 4) Выдать квесты пользователю (если ещё не выданы)
    ensure_user_quests(p_user_id);

    COMMIT;
END start_session;




--------------------------------------------------------------------
-- Завершить сессию
--------------------------------------------------------------------
PROCEDURE end_session(
    p_session_id NUMBER
)
IS
    v_user_id       NUMBER;
    v_farm_id       NUMBER;
    v_start_day     NUMBER;
    v_end_day       NUMBER;
    v_coins_start   NUMBER;
    v_coins_end     NUMBER;
    v_profit        NUMBER;
    v_success       NUMBER;
BEGIN
    -- Получаем данные сессии
    SELECT user_id, farm_id, current_day, coins_start
    INTO v_user_id, v_farm_id, v_start_day, v_coins_start
    FROM sessions
    WHERE session_id = p_session_id;

    -- День окончания и монеты
    SELECT current_day INTO v_end_day FROM sessions WHERE session_id = p_session_id;
    SELECT coins INTO v_coins_end FROM farms WHERE farm_id = v_farm_id;

    -- Расчет прибыли и успеха
    v_profit := v_coins_end - v_coins_start;
    IF (v_end_day - v_start_day + 1) = 0 THEN
        v_success := 0;
    ELSE
        v_success := v_profit / (v_end_day - v_start_day + 1);
    END IF;

    -- Записываем историю
    INSERT INTO session_history(
        session_id, user_id, farm_id,
        start_day, end_day,
        coins_start, coins_end,
        profit, success
    ) VALUES (
        p_session_id, v_user_id, v_farm_id,
        v_start_day, v_end_day,
        v_coins_start, v_coins_end,
        v_profit, v_success
    );

    -- Закрываем сессию
    UPDATE sessions
    SET status = 'CLOSED',
        coins_end = v_coins_end,
        end_day = v_end_day,
        last_activity = SYSDATE
    WHERE session_id = p_session_id;
END end_session;

--------------------------------------------------------------------
-- CLOSE ACTIVE SESSION
--------------------------------------------------------------------
PROCEDURE close_active_session(p_user_id IN NUMBER) IS
BEGIN
    UPDATE sessions
    SET status = 'CLOSED',
        end_time = SYSDATE
    WHERE user_id = p_user_id
      AND status = 'ACTIVE';

    COMMIT;
END close_active_session;

FUNCTION get_today_weather(p_session_id NUMBER)
RETURN NUMBER
IS
    v_weather NUMBER;
BEGIN
    SELECT weather_id
      INTO v_weather
      FROM sessions
     WHERE session_id = p_session_id;

    RETURN v_weather;
END get_today_weather;


--------------------------------------------------------------------
-- 5. Животные: сбор продукции (FIX)
--------------------------------------------------------------------
PROCEDURE collect_animal_product(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
)
IS
    v_farm         NUMBER := get_farm_id_by_session(p_session_id);
    v_day          NUMBER;

    v_res_id       NUMBER;
    v_animal_obj   NUMBER;
    v_last_fed_day NUMBER;
    v_mood         NUMBER;

    v_product_obj  NUMBER;
    v_qty          NUMBER;
    v_product_name VARCHAR2(100);

    v_user_id      NUMBER;
BEGIN
    tick_session(p_session_id);

    SELECT current_day, user_id
      INTO v_day, v_user_id
      FROM sessions
     WHERE session_id = p_session_id;

    -- Животное на тайле
    SELECT fr.resource_id,
           fr.object_id,
           NVL(fr.last_fed_day, -1),
           NVL(fr.mood, 0)
      INTO v_res_id, v_animal_obj, v_last_fed_day, v_mood
      FROM farm_resources fr
     WHERE fr.farm_id = v_farm
       AND fr.resource_kind = 'ANIMAL'
       AND fr.x = p_x
       AND fr.y = p_y
     FOR UPDATE;

    -- 1) Если сегодня не кормили — нельзя собирать
    IF v_last_fed_day <> v_day THEN
        RAISE_APPLICATION_ERROR(-20020, 'Сначала покорми животное сегодня.');
    END IF;

    -- 2) Если уже собрали сегодня — нельзя повторно
    IF v_mood = 0 THEN
        RAISE_APPLICATION_ERROR(-20021, 'Продукция уже собрана сегодня.');
    END IF;

    -- Определяем продукт
    SELECT product_object_id, base_qty
      INTO v_product_obj, v_qty
      FROM animal_products
     WHERE animal_object_id = v_animal_obj;

    SELECT name
      INTO v_product_name
      FROM objects
     WHERE object_id = v_product_obj;

    -- Кладём в инвентарь
    add_to_inventory(v_farm, v_product_name, v_qty);

    -- Сбрасываем “готовность” (чтобы второй раз в этот день не собрать)
    UPDATE farm_resources
       SET mood = 0
     WHERE resource_id = v_res_id;

    spend_energy(p_session_id, 1);

    -- Для квестов COLLECT
    BEGIN
        progress_quest(v_user_id, 'COLLECT');
    EXCEPTION
        WHEN OTHERS THEN NULL;
    END;

END collect_animal_product;



-- ==========================================================
-- КВЕСТЫ: выдача квестов пользователю
-- ==========================================================
PROCEDURE ensure_user_quests(p_user_id NUMBER)
IS
BEGIN
  INSERT INTO user_quests(user_id, quest_id, progress, status, started_day, completed_day)
  SELECT p_user_id, q.quest_id, 0, 'ACTIVE', NULL, NULL
    FROM quests q
   WHERE NOT EXISTS (
     SELECT 1
       FROM user_quests uq
      WHERE uq.user_id = p_user_id
        AND uq.quest_id = q.quest_id
   );
END ensure_user_quests;



-- ==========================================================
-- КВЕСТЫ: прогресс по событию
-- p_event: 'PLOW'/'PLANT'/'WATER'/'HARVEST'/'SELL'/'CRAFT'/'BUILD'/'FEED'/'COLLECT'/'ORDER'/'SLEEP'/'UPGRADE'/'BUY_SEED'
-- ==========================================================
PROCEDURE progress_quest(p_user_id NUMBER, p_event VARCHAR2)
IS
  v_evt VARCHAR2(50) := UPPER(TRIM(p_event));
BEGIN
  ensure_user_quests(p_user_id);

  UPDATE user_quests uq
     SET uq.progress = NVL(uq.progress,0) + 1
   WHERE uq.user_id = p_user_id
     AND uq.status  = 'ACTIVE'
     AND EXISTS (
       SELECT 1
         FROM quests q
        WHERE q.quest_id = uq.quest_id
          AND UPPER(q.description) LIKE v_evt || '|%'
     );

  UPDATE user_quests uq
     SET uq.status = 'COMPLETED'
   WHERE uq.user_id = p_user_id
     AND uq.status  = 'ACTIVE'
     AND NVL(uq.progress,0) >= (
       SELECT q.target_amount
         FROM quests q
        WHERE q.quest_id = uq.quest_id
     );
END progress_quest;


-- ==========================================================
-- КВЕСТЫ: список квестов пользователя
-- ==========================================================
PROCEDURE get_user_quests(
  p_user_id NUMBER,
  p_rc      OUT SYS_REFCURSOR
)
IS
BEGIN
  ensure_user_quests(p_user_id);

  OPEN p_rc FOR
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
   WHERE uq.user_id = p_user_id
   ORDER BY uq.quest_id;
END get_user_quests;




-- ==========================================================
-- КВЕСТЫ: получить награду
-- ==========================================================
FUNCTION claim_quest_reward(
  p_user_id       NUMBER,
  p_user_quest_id NUMBER
) RETURN VARCHAR2
IS
  v_farm   NUMBER;
  v_reward NUMBER;
  v_status VARCHAR2(20);
BEGIN
  SELECT farm_id INTO v_farm FROM farms WHERE user_id = p_user_id;

  SELECT uq.status, q.reward_coins
    INTO v_status, v_reward
    FROM user_quests uq
    JOIN quests q ON q.quest_id = uq.quest_id
   WHERE uq.user_quest_id = p_user_quest_id
     AND uq.user_id = p_user_id
   FOR UPDATE;

  IF v_status <> 'COMPLETED' THEN
    RETURN 'Нельзя забрать: статус=' || v_status;
  END IF;

  UPDATE farms
     SET coins = NVL(coins,0) + NVL(v_reward,0)
   WHERE farm_id = v_farm;

  UPDATE user_quests
     SET status = 'CLAIMED'
   WHERE user_quest_id = p_user_quest_id
     AND user_id = p_user_id;
     
     update_rating(v_farm);


  RETURN 'Награда: +' || v_reward || ' монет';
EXCEPTION
  WHEN NO_DATA_FOUND THEN
    RETURN 'Квест не найден';
  WHEN OTHERS THEN
    RETURN SQLERRM;
END claim_quest_reward;




PROCEDURE tick_session(p_session_id NUMBER)
IS
    v_farm          NUMBER;
    v_last_activity DATE;
    v_old_day       NUMBER;
    v_new_day       NUMBER;
    v_hours_passed  NUMBER;
    v_energy_gain   NUMBER;
    v_current_time  DATE := SYSDATE;
    v_day_delta     NUMBER;
    v_weather_id    NUMBER;
BEGIN
    SELECT farm_id, last_activity, current_day
      INTO v_farm, v_last_activity, v_old_day
      FROM sessions
     WHERE session_id = p_session_id
     FOR UPDATE;

    v_hours_passed := FLOOR((v_current_time - v_last_activity) * 24);

    IF v_hours_passed < 1 THEN
        UPDATE sessions
           SET last_activity = v_current_time
         WHERE session_id = p_session_id;
        RETURN;
    END IF;

    -- реген энергии
    v_energy_gain := v_hours_passed * 5;
    UPDATE farms
       SET energy = LEAST(energy + v_energy_gain, 100)
     WHERE farm_id = v_farm;

    v_new_day := v_old_day + TRUNC(v_hours_passed / 24);

    IF v_new_day > v_old_day THEN
        v_day_delta := v_new_day - v_old_day;
        
        update_rating(v_farm);


        UPDATE sessions
           SET current_day = v_new_day,
               last_activity = v_current_time
         WHERE session_id = p_session_id;

        check_expired_orders(p_session_id);
        generate_daily_orders(v_farm);

        SELECT weather_id
          INTO v_weather_id
          FROM sessions
         WHERE session_id = p_session_id;

        -- рост культур
        FOR r IN (
            SELECT fr.resource_id,
                   fr.growth_stage,
                   fr.last_watered_day,
                   o.growth_days
              FROM farm_resources fr
              JOIN objects o ON o.object_id = fr.object_id
             WHERE fr.farm_id = v_farm
               AND fr.resource_kind = 'CROP'
        ) LOOP
            IF r.last_watered_day = v_old_day THEN
                UPDATE farm_resources
                   SET growth_stage =
                       LEAST(NVL(r.growth_stage,0) + v_day_delta, r.growth_days)
                 WHERE resource_id = r.resource_id;
            ELSE
                UPDATE farm_resources
                   SET dead_counter = NVL(dead_counter,0) + 1
                 WHERE resource_id = r.resource_id;
            END IF;
        END LOOP;

        -- дождь = автополив
        IF v_weather_id = 2 THEN
            UPDATE farm_resources
               SET last_watered_day = v_new_day
             WHERE farm_id = v_farm
               AND resource_kind = 'CROP';
        END IF;

    ELSE
        UPDATE sessions
           SET last_activity = v_current_time
         WHERE session_id = p_session_id;
    END IF;
END tick_session;




--------------------------------------------------------------------
-- Получить object_id по имени
--------------------------------------------------------------------
FUNCTION get_object_id(p_name VARCHAR2)
RETURN NUMBER
IS
    v_id NUMBER;
BEGIN
    SELECT object_id
      INTO v_id
      FROM objects
     WHERE UPPER(TRIM(name)) = UPPER(TRIM(p_name));

    RETURN v_id;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20001,'Объект не найден: '||p_name);
END get_object_id;

--------------------------------------------------------------------
-- Добавить в инвентарь
--------------------------------------------------------------------
PROCEDURE add_to_inventory(
    p_farm_id NUMBER,
    p_obj_name VARCHAR2,
    p_qty NUMBER
)
IS
    v_obj NUMBER := get_object_id(p_obj_name);
    v_have NUMBER;
BEGIN
    BEGIN
        SELECT quantity INTO v_have
        FROM farm_resources
        WHERE farm_id=p_farm_id AND object_id=v_obj AND resource_kind='INVENTORY'
        FOR UPDATE;

        UPDATE farm_resources
        SET quantity = quantity + p_qty
        WHERE farm_id=p_farm_id AND object_id=v_obj AND resource_kind='INVENTORY';

    EXCEPTION WHEN NO_DATA_FOUND THEN
        INSERT INTO farm_resources(
            resource_id, farm_id, resource_kind, object_id, quantity
        ) VALUES (
            farm_resources_seq.NEXTVAL, p_farm_id, 'INVENTORY', v_obj, p_qty
        );
    END;
END add_to_inventory;

PROCEDURE add_to_inventory(
    p_farm_id   NUMBER,
    p_object_id NUMBER,
    p_qty       NUMBER
)
IS
    v_have NUMBER;
BEGIN
    BEGIN
        SELECT quantity
          INTO v_have
          FROM farm_resources
         WHERE farm_id = p_farm_id
           AND object_id = p_object_id
           AND resource_kind = 'INVENTORY'
         FOR UPDATE;

        UPDATE farm_resources
           SET quantity = quantity + p_qty
         WHERE farm_id = p_farm_id
           AND object_id = p_object_id
           AND resource_kind = 'INVENTORY';

    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            INSERT INTO farm_resources(
                resource_id, farm_id, resource_kind, object_id, quantity
            ) VALUES (
                farm_resources_seq.NEXTVAL, p_farm_id, 'INVENTORY', p_object_id, p_qty
            );
    END;
END add_to_inventory;

--------------------------------------------------------------------
-- Удалить из инвентаря
--------------------------------------------------------------------
PROCEDURE remove_from_inventory(
    p_farm_id NUMBER,
    p_obj_name VARCHAR2,
    p_qty NUMBER
)
IS
    v_obj NUMBER := get_object_id(p_obj_name);
    v_have NUMBER;
BEGIN
    SELECT quantity INTO v_have
    FROM farm_resources
    WHERE farm_id=p_farm_id AND object_id=v_obj AND resource_kind='INVENTORY'
    FOR UPDATE;

    IF v_have < p_qty THEN
        RAISE_APPLICATION_ERROR(-20001,'Недостаточно ресурса: '||p_obj_name);
    END IF;

    IF v_have = p_qty THEN
        DELETE FROM farm_resources
        WHERE farm_id=p_farm_id AND object_id=v_obj AND resource_kind='INVENTORY';
    ELSE
        UPDATE farm_resources
        SET quantity = v_have - p_qty
        WHERE farm_id=p_farm_id AND object_id=v_obj AND resource_kind='INVENTORY';
    END IF;
END remove_from_inventory;

--------------------------------------------------------------------
-- 11. Вспашка
--------------------------------------------------------------------
FUNCTION plow_tile(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER;
    v_tile_state VARCHAR2(20);
BEGIN
    farm_game.tick_session(p_session_id);
    v_farm := get_farm_id_by_session(p_session_id);

    SELECT state INTO v_tile_state
    FROM farm_tiles
    WHERE farm_id = v_farm AND x = p_x AND y = p_y
    FOR UPDATE;

    IF v_tile_state <> 'EMPTY' THEN
        RAISE_APPLICATION_ERROR(-20005, 'Тайл (' || p_x || ',' || p_y || ') уже обработан или занят.');
    END IF;

    UPDATE farm_tiles
    SET state = 'PLOWED'
    WHERE farm_id = v_farm AND x = p_x AND y = p_y;

    farm_game.spend_energy(p_session_id, 1);
    RETURN 'OK';

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20006, 'Тайл (' || p_x || ',' || p_y || ') не найден.');
END plow_tile;


--------------------------------------------------------------------
-- 12. Посадка
--------------------------------------------------------------------
FUNCTION plant_crop(
    p_session_id NUMBER,
    p_seed_object_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_state VARCHAR2(20);
    v_day NUMBER;
    v_seed_name objects.name%TYPE;
    v_crop_id NUMBER;
BEGIN
    tick_session(p_session_id);

    SELECT current_day INTO v_day
      FROM sessions
     WHERE session_id = p_session_id;

    SELECT state INTO v_state
      FROM farm_tiles
     WHERE farm_id = v_farm AND x = p_x AND y = p_y
     FOR UPDATE;

    IF v_state <> 'PLOWED' THEN
        RAISE_APPLICATION_ERROR(-20001, 'Нужно сначала вспахать тайл.');
    END IF;

    -- seed должен существовать
    SELECT name INTO v_seed_name
      FROM objects
     WHERE object_id = p_seed_object_id
       AND object_type = 'SEED';

    -- seed -> crop
    SELECT crop_object_id INTO v_crop_id
      FROM crop_mapping
     WHERE seed_object_id = p_seed_object_id;

    -- списываем 1 семя
    remove_from_inventory(v_farm, v_seed_name, 1);

    -- создаём ресурс-культуру (лежит CROP, а не SEED!)
    INSERT INTO farm_resources(
        resource_id, farm_id, resource_kind, object_id,
        x, y,
        planted_day, growth_stage,
        last_watered_day, dead_counter,
        is_fertilized, has_drip_irrigation
    ) VALUES (
        farm_resources_seq.NEXTVAL, v_farm, 'CROP', v_crop_id,
        p_x, p_y,
        v_day, 0,
        NULL, 0,
        0, 0
    );

    UPDATE farm_tiles
       SET state = 'OCCUPIED'
     WHERE farm_id = v_farm AND x = p_x AND y = p_y;

    spend_energy(p_session_id, 2);
    RETURN 'OK';
END plant_crop;


--------------------------------------------------------------------
-- Проверка на дождь
--------------------------------------------------------------------
FUNCTION is_rainy_day(
    p_session_id NUMBER
) RETURN BOOLEAN
IS
    v_weather_id NUMBER;
BEGIN
    SELECT weather_id INTO v_weather_id
    FROM sessions
    WHERE session_id = p_session_id;

    -- Дождь = weather_id = 2
    IF v_weather_id = 2 THEN
        RETURN TRUE;
    ELSE
        RETURN FALSE;
    END IF;
END is_rainy_day;

--------------------------------------------------------------------
-- 13. Полив
--------------------------------------------------------------------
FUNCTION water_tile(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_day NUMBER;
    v_id NUMBER;
BEGIN
    tick_session(p_session_id);

    SELECT current_day INTO v_day
      FROM sessions
     WHERE session_id = p_session_id;

    SELECT resource_id INTO v_id
      FROM farm_resources
     WHERE farm_id = v_farm
       AND resource_kind = 'CROP'
       AND x = p_x AND y = p_y
     FOR UPDATE;

    UPDATE farm_resources
       SET last_watered_day = v_day
     WHERE resource_id = v_id;

    spend_energy(p_session_id, 1);
    RETURN 'OK';
END water_tile;



--------------------------------------------------------------------
-- 14. Сбор урожая
--------------------------------------------------------------------
FUNCTION harvest_tile(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_res_id NUMBER;
    v_crop_id NUMBER;
    v_stage NUMBER;
    v_growth_days NUMBER;
    v_yield NUMBER;
    v_product_id NUMBER;
    v_product_name objects.name%TYPE;
BEGIN
    tick_session(p_session_id);

    SELECT resource_id, object_id, NVL(growth_stage,0)
      INTO v_res_id, v_crop_id, v_stage
      FROM farm_resources
     WHERE farm_id = v_farm
       AND resource_kind = 'CROP'
       AND x = p_x AND y = p_y
     FOR UPDATE;

    SELECT NVL(growth_days,0), NVL(base_yield,1)
      INTO v_growth_days, v_yield
      FROM objects
     WHERE object_id = v_crop_id;

    IF v_stage < v_growth_days THEN
        RAISE_APPLICATION_ERROR(-20013, 'Культура ещё не созрела.');
    END IF;

    SELECT product_object_id INTO v_product_id
      FROM crop_mapping
     WHERE crop_object_id = v_crop_id;

    SELECT name INTO v_product_name
      FROM objects
     WHERE object_id = v_product_id;

    add_to_inventory(v_farm, v_product_name, v_yield);

    DELETE FROM farm_resources WHERE resource_id = v_res_id;

    UPDATE farm_tiles
       SET state = 'EMPTY'
     WHERE farm_id = v_farm AND x = p_x AND y = p_y;

    spend_energy(p_session_id, 2);
    RETURN 'OK';
END harvest_tile;


FUNCTION buy_animal(
  p_session_id       NUMBER,
  p_animal_object_id NUMBER,
  p_x                NUMBER,
  p_y                NUMBER
) RETURN VARCHAR2
IS
  v_farm   NUMBER := get_farm_id_by_session(p_session_id);
  v_name   objects.name%TYPE;
  v_price  NUMBER;

  -- координаты, которые реально используем
  v_x NUMBER := p_x;
  v_y NUMBER := p_y;

  -- нужно ли требовать постройку и какую (по имени здания в OBJECTS.NAME)
  v_need_building_name VARCHAR2(100);

  -- выбранная постройка (bbox)
  v_bid NUMBER;
  v_bx  NUMBER; v_by NUMBER; v_bw NUMBER; v_bh NUMBER;

  ----------------------------------------------------------------------
  -- util: проверка свободности клетки
  ----------------------------------------------------------------------
  FUNCTION is_free_cell(px NUMBER, py NUMBER) RETURN BOOLEAN IS
    c NUMBER;
  BEGIN
    -- 1) в пределах карты (1..40)
    IF px < 1 OR py < 1 OR px > 40 OR py > 40 THEN
      RETURN FALSE;
    END IF;

    -- 2) не занято постройкой (bbox)
    SELECT COUNT(*) INTO c
      FROM farm_buildings b
     WHERE b.farm_id = v_farm
       AND px BETWEEN b.x AND (b.x + b.width  - 1)
       AND py BETWEEN b.y AND (b.y + b.height - 1);
    IF c > 0 THEN
      RETURN FALSE;
    END IF;

    -- 3) не занято ресурсом/объектом (включая животных)
    SELECT COUNT(*) INTO c
      FROM farm_resources r
     WHERE r.farm_id = v_farm
       AND r.x = px AND r.y = py;
    IF c > 0 THEN
      RETURN FALSE;
    END IF;

    -- 4) tile должен существовать и быть не OCCUPIED
    SELECT COUNT(*) INTO c
      FROM farm_tiles t
     WHERE t.farm_id = v_farm
       AND t.x = px AND t.y = py
       AND NVL(t.state,'FREE') <> 'OCCUPIED';
    IF c = 0 THEN
      RETURN FALSE;
    END IF;

    RETURN TRUE;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN
      RETURN FALSE;
  END;

  ----------------------------------------------------------------------
  -- util: найти точку рядом с постройкой
  ----------------------------------------------------------------------
  PROCEDURE find_spawn_near_building IS
  BEGIN
    -- радиус 1..6 вокруг bbox постройки
    FOR r IN 1..6 LOOP
      FOR dx IN -r..(v_bw + r) LOOP
        FOR dy IN -r..(v_bh + r) LOOP
          DECLARE
            px NUMBER := v_bx + dx;
            py NUMBER := v_by + dy;
          BEGIN
            IF is_free_cell(px, py) THEN
              v_x := px;
              v_y := py;
              RETURN;
            END IF;
          END;
        END LOOP;
      END LOOP;
    END LOOP;

    RAISE_APPLICATION_ERROR(-20085, 'Нет свободного места рядом с постройкой для животного.');
  END;

BEGIN
  tick_session(p_session_id);

  ----------------------------------------------------------------------
  -- 1) Проверяем, что объект - животное + цена
  ----------------------------------------------------------------------
  SELECT name, NVL(base_buy_price, 0)
    INTO v_name, v_price
    FROM objects
   WHERE object_id = p_animal_object_id
     AND object_type = 'ANIMAL';

  ----------------------------------------------------------------------
  -- 2) Определяем требуемую постройку по имени животного
  ----------------------------------------------------------------------
  IF UPPER(v_name) LIKE UPPER('%КОРОВ%') THEN
    v_need_building_name := 'Коровник';
  ELSIF UPPER(v_name) LIKE UPPER('%КУР%') THEN
    v_need_building_name := 'Курятник';
  ELSE
    v_need_building_name := NULL;
  END IF;

  ----------------------------------------------------------------------
  -- 3) Если нужна постройка — проверяем что она есть (JOIN по b.object_id)
  ----------------------------------------------------------------------
  IF v_need_building_name IS NOT NULL THEN

    SELECT MIN(b.building_id)
      INTO v_bid
      FROM farm_buildings b
      JOIN objects o ON o.object_id = b.object_id
     WHERE b.farm_id = v_farm
       AND UPPER(o.name) LIKE UPPER('%' || v_need_building_name || '%');

    IF v_bid IS NULL THEN
      RAISE_APPLICATION_ERROR(
        -20020,
        'Нельзя купить "'||v_name||'" без постройки: '||v_need_building_name||'.'
      );
    END IF;

    SELECT b.x, b.y, b.width, b.height
      INTO v_bx, v_by, v_bw, v_bh
      FROM farm_buildings b
     WHERE b.farm_id = v_farm
       AND b.building_id = v_bid;

    -- 3.1) Если клик невалиден/занят или далеко — автоспавн рядом
    IF NOT is_free_cell(v_x, v_y) THEN
      find_spawn_near_building;
    ELSE
      IF (v_x < v_bx - 6 OR v_x > v_bx + v_bw + 6 OR
          v_y < v_by - 6 OR v_y > v_by + v_bh + 6) THEN
        find_spawn_near_building;
      END IF;
    END IF;

  ELSE
    -- если животное без требования постройки — просто проверяем клик
    IF NOT is_free_cell(v_x, v_y) THEN
      RAISE_APPLICATION_ERROR(-20083, 'Нельзя поставить животное в эту клетку.');
    END IF;
  END IF;

  ----------------------------------------------------------------------
  -- 4) Списываем монеты
  ----------------------------------------------------------------------
  UPDATE farms
     SET coins = coins - v_price
   WHERE farm_id = v_farm
     AND coins >= v_price;

  IF SQL%ROWCOUNT = 0 THEN
    RAISE_APPLICATION_ERROR(-20023, 'Недостаточно монет.');
  END IF;

  ----------------------------------------------------------------------
  -- 5) Создаём животное
  ----------------------------------------------------------------------
  INSERT INTO farm_resources(
    resource_id, farm_id, session_id,
    resource_kind, object_id,
    x, y,
    mood, last_fed_day, quantity
  ) VALUES (
    farm_resources_seq.NEXTVAL, v_farm, p_session_id,
    'ANIMAL', p_animal_object_id,
    v_x, v_y,
    50, NULL, NULL
  );

  ----------------------------------------------------------------------
  -- 6) Помечаем тайл занятым
  ----------------------------------------------------------------------
  UPDATE farm_tiles
     SET state = 'OCCUPIED'
   WHERE farm_id = v_farm AND x = v_x AND y = v_y;

  IF SQL%ROWCOUNT = 0 THEN
    RAISE_APPLICATION_ERROR(
      -20084,
      'Не найден tile для размещения животного (x='||v_x||', y='||v_y||').'
    );
  END IF;

  spend_energy(p_session_id, 1);

  RETURN 'OK';

EXCEPTION
  WHEN NO_DATA_FOUND THEN
    RAISE_APPLICATION_ERROR(
      -20086,
      'Животное не найдено (object_id=' || p_animal_object_id || ')'
    );
  WHEN OTHERS THEN
    RAISE;
END buy_animal;




--------------------------------------------------------------------
-- 15. Кормление животных
--------------------------------------------------------------------
--------------------------------------------------------------------
-- 15. Кормление животных (FIX)
--------------------------------------------------------------------
--------------------------------------------------------------------
-- 15. Кормление животных (FIX)
--------------------------------------------------------------------
FUNCTION feed_animal(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm         NUMBER := get_farm_id_by_session(p_session_id);
    v_id           NUMBER;
    v_day          NUMBER;
    v_last_fed_day NUMBER;
    v_user_id      NUMBER;
BEGIN
    tick_session(p_session_id);

    SELECT current_day, user_id
      INTO v_day, v_user_id
      FROM sessions
     WHERE session_id = p_session_id;

    BEGIN
        SELECT resource_id, NVL(last_fed_day, -1)
          INTO v_id, v_last_fed_day
          FROM farm_resources
         WHERE farm_id = v_farm
           AND x = p_x AND y = p_y
           AND resource_kind = 'ANIMAL'
         FOR UPDATE;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RETURN 'На этом тайле нет животного.';
    END;

    -- Уже кормили сегодня
    IF v_last_fed_day = v_day THEN
        RETURN 'Животное уже накормлено сегодня.';
    END IF;

    -- Списание корма
    remove_from_inventory(v_farm, 'Корм', 1);

    -- Помечаем: сегодня накормлено + “продукция готова”
    UPDATE farm_resources
       SET last_fed_day = v_day,
           mood = 1
     WHERE resource_id = v_id;

    spend_energy(p_session_id, 1);

    -- Прогресс квестов (если есть)
    BEGIN
        progress_quest(v_user_id, 'FEED');
    EXCEPTION
        WHEN OTHERS THEN NULL;
    END;

    RETURN 'OK';
END feed_animal;




--------------------------------------------------------------------
-- 16. Удобрение
--------------------------------------------------------------------
FUNCTION apply_fertilizer(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_id NUMBER;
BEGIN
    tick_session(p_session_id);

    SELECT resource_id INTO v_id
      FROM farm_resources
     WHERE farm_id = v_farm
       AND resource_kind = 'CROP'
       AND x = p_x AND y = p_y
     FOR UPDATE;

    remove_from_inventory(v_farm, 'Компост', 1);

    UPDATE farm_resources
       SET is_fertilized = 1
     WHERE resource_id = v_id;

    spend_energy(p_session_id, 1);
    RETURN 'OK';
END apply_fertilizer;



FUNCTION apply_drip_irrigation(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER;
    v_id NUMBER; -- resource_id культуры
BEGIN
    farm_game.tick_session(p_session_id);
    v_farm := farm_game.get_farm_id_by_session(p_session_id);

    -- 2. Проверка наличия культуры на тайле
    BEGIN
        SELECT resource_id INTO v_id
        FROM farm_resources
        WHERE farm_id = v_farm  
          AND x = p_x  
          AND y = p_y  
          AND resource_kind = 'CROP'
        FOR UPDATE;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20011, 'На этом тайле нет культуры для капельного полива.');
    END;

    -- 3. Списание предмета "Набор_Ирригации" (Пример)
    farm_game.remove_from_inventory(v_farm, 'Набор_Ирригации', 1); 

    -- 4. Обновление статуса культуры
    UPDATE farm_resources
    SET has_drip_irrigation = 1
    WHERE resource_id = v_id;

    -- 5. Списание энергии
    farm_game.spend_energy(p_session_id, 2);
    
    RETURN 'OK';
END apply_drip_irrigation;

--------------------------------------------------------------------
-- 18. Постройка здания 
--------------------------------------------------------------------
FUNCTION build_structure(
    p_session_id NUMBER,
    p_object_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_name objects.name%TYPE;
    v_w NUMBER;
    v_h NUMBER;
    v_price NUMBER;
    v_cnt NUMBER;
    v_day NUMBER;
BEGIN
    tick_session(p_session_id);

    SELECT current_day INTO v_day
      FROM sessions
     WHERE session_id = p_session_id;

    SELECT name, width, height, NVL(base_buy_price,0)
      INTO v_name, v_w, v_h, v_price
      FROM objects
     WHERE object_id = p_object_id
       AND object_type = 'BUILDING';

    -- проверка выхода за карту
    IF p_x < 1 OR p_y < 1 OR p_x + v_w - 1 > 40 OR p_y + v_h - 1 > 40 THEN
        RAISE_APPLICATION_ERROR(-20060, 'Постройка не помещается на карту.');
    END IF;

    -- проверка пересечений
    SELECT COUNT(*) INTO v_cnt
      FROM farm_buildings b
     WHERE b.farm_id = v_farm
       AND NOT (
         (b.x + b.width  - 1) < p_x OR
         (p_x + v_w - 1) < b.x OR
         (b.y + b.height - 1) < p_y OR
         (p_y + v_h - 1) < b.y
       );

    IF v_cnt > 0 THEN
        RAISE_APPLICATION_ERROR(-20061, 'Здесь уже есть постройка.');
    END IF;

    -- списание монет
    UPDATE farms
       SET coins = coins - v_price
     WHERE farm_id = v_farm
       AND coins >= v_price;

    IF SQL%ROWCOUNT = 0 THEN
        RAISE_APPLICATION_ERROR(-20023, 'Недостаточно монет.');
    END IF;

    -- запись постройки
    INSERT INTO farm_buildings(
        building_id, farm_id, object_id,
        x, y, width, height,
        building_level, placed_day
    ) VALUES (
        farm_buildings_seq.NEXTVAL, v_farm, p_object_id,
        p_x, p_y, v_w, v_h,
        1, v_day
    );

    place_multi_tile_object(v_farm, v_name, p_x, p_y, v_w, v_h);

    spend_energy(p_session_id, 2);
    RETURN 'OK';
END build_structure;



--------------------------------------------------------------------
-- 19. Улучшения 
--------------------------------------------------------------------
FUNCTION upgrade_house(p_session_id NUMBER) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);

    v_bid NUMBER;
    v_x   NUMBER;
    v_y   NUMBER;
    v_lvl NUMBER;

    v_curr_obj NUMBER;
    v_curr_name VARCHAR2(100);

    v_next_name VARCHAR2(100);
    v_next_obj  NUMBER;

    v_w NUMBER;
    v_h NUMBER;
    v_price NUMBER;
BEGIN
    tick_session(p_session_id);

    -- 1) Находим ID записи дома (без FOR UPDATE и без join)
    SELECT b.building_id
      INTO v_bid
      FROM farm_buildings b
      WHERE b.farm_id = v_farm
        AND b.object_id IN (SELECT object_id FROM objects WHERE name LIKE 'Дом%')
      ORDER BY b.building_level DESC
      FETCH FIRST 1 ROWS ONLY;

    -- 2) Блокируем конкретную строку farm_buildings
    SELECT object_id, x, y, building_level
      INTO v_curr_obj, v_x, v_y, v_lvl
      FROM farm_buildings
      WHERE building_id = v_bid
      FOR UPDATE;

    -- 3) Имя текущего дома
    SELECT name INTO v_curr_name
      FROM objects
     WHERE object_id = v_curr_obj;

    -- 4) Следующий уровень
    v_next_name := 'Дом (ур.' || (v_lvl + 1) || ')';
    v_next_obj  := get_object_id(v_next_name);

    SELECT width, height, NVL(base_buy_price,0)
      INTO v_w, v_h, v_price
      FROM objects
     WHERE object_id = v_next_obj;

    UPDATE farms
       SET coins = coins - v_price
     WHERE farm_id = v_farm
       AND coins >= v_price;

    IF SQL%ROWCOUNT = 0 THEN
        RAISE_APPLICATION_ERROR(-20023,'Недостаточно монет.');
    END IF;

    UPDATE farm_buildings
       SET object_id = v_next_obj,
           width = v_w,
           height = v_h,
           building_level = v_lvl + 1
     WHERE building_id = v_bid;

    place_multi_tile_object(v_farm, v_next_name, v_x, v_y, v_w, v_h);

    spend_energy(p_session_id, 10);
    RETURN 'OK';
EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20070, 'Дом не найден для улучшения.');
END upgrade_house;

FUNCTION upgrade_building(
    p_session_id NUMBER,
    p_x NUMBER,
    p_y NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);

    v_bid NUMBER;
    v_obj NUMBER;
    v_lvl NUMBER;

    v_name VARCHAR2(100);
    v_next_name VARCHAR2(100);
    v_next_obj NUMBER;

    v_w NUMBER;
    v_h NUMBER;
    v_price NUMBER;
BEGIN
    tick_session(p_session_id);

    -- находим постройку по координате главного тайла
    SELECT building_id, object_id, building_level
      INTO v_bid, v_obj, v_lvl
      FROM farm_buildings
     WHERE farm_id = v_farm
       AND x = p_x
       AND y = p_y
     FOR UPDATE;

    SELECT name INTO v_name
      FROM objects
     WHERE object_id = v_obj;

    -- следующий уровень по шаблону "(ур.N)"
    v_next_name := REGEXP_REPLACE(
        v_name,
        '\(ур\.\d+\)',
        '(ур.' || (v_lvl + 1) || ')'
    );

    v_next_obj := get_object_id(v_next_name);

    SELECT width, height, NVL(base_buy_price,0)
      INTO v_w, v_h, v_price
      FROM objects
     WHERE object_id = v_next_obj
       AND object_type = 'BUILDING';

    UPDATE farms
       SET coins = coins - v_price
     WHERE farm_id = v_farm
       AND coins >= v_price;

    IF SQL%ROWCOUNT = 0 THEN
        RAISE_APPLICATION_ERROR(-20023,'Недостаточно монет.');
    END IF;

    UPDATE farm_buildings
       SET object_id = v_next_obj,
           width = v_w,
           height = v_h,
           building_level = v_lvl + 1
     WHERE building_id = v_bid;

    place_multi_tile_object(v_farm, v_next_name, p_x, p_y, v_w, v_h);

    spend_energy(p_session_id, 6);
    RETURN 'OK';

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20071,'Постройка не найдена или нет следующего уровня.');
END upgrade_building;





--------------------------------------------------------------------
-- 20. Инструменты 
--------------------------------------------------------------------

FUNCTION get_tool_level(
    p_farm_id NUMBER,
    p_tool_id NUMBER
) RETURN NUMBER
IS
    v_level NUMBER;
BEGIN
    SELECT tool_level INTO v_level
    FROM farm_tools
    WHERE farm_id = p_farm_id AND object_id = p_tool_id;
    
    RETURN NVL(v_level, 0);
EXCEPTION WHEN NO_DATA_FOUND THEN
    RETURN 0;
END get_tool_level;

FUNCTION upgrade_tool(
    p_session_id NUMBER,
    p_tool_name  VARCHAR2
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_tool_id NUMBER;
    v_current_level NUMBER := 0;
    v_cost_coins NUMBER := 100;
BEGIN
    farm_game.tick_session(p_session_id);

    v_tool_id := get_object_id(p_tool_name);
    IF v_tool_id IS NULL THEN
        RETURN 'Инструмент не найден: ' || p_tool_name;
    END IF;

    -- гарантируем, что запись в farm_tools существует
    BEGIN
        SELECT tool_level
          INTO v_current_level
          FROM farm_tools
         WHERE farm_id = v_farm AND object_id = v_tool_id
         FOR UPDATE;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            INSERT INTO farm_tools(farm_id, object_id, tool_level)
            VALUES (v_farm, v_tool_id, 0);
            v_current_level := 0;
    END;

    -- списание монет
    UPDATE farms
       SET coins = coins - v_cost_coins
     WHERE farm_id = v_farm AND coins >= v_cost_coins;

    IF SQL%ROWCOUNT = 0 THEN
        RETURN 'Недостаточно монет для улучшения';
    END IF;

    UPDATE farm_tools
       SET tool_level = v_current_level + 1
     WHERE farm_id = v_farm AND object_id = v_tool_id;

    farm_game.spend_energy(p_session_id, 5);

    RETURN 'Инструмент ' || p_tool_name || ' улучшен до уровня ' || (v_current_level + 1);

EXCEPTION
    WHEN OTHERS THEN
        RETURN 'Ошибка улучшения: ' || SQLERRM;
END upgrade_tool;


PROCEDURE upgrade_tools(
    p_session_id NUMBER
)
IS
BEGIN
    -- Реализация отсутствует
    NULL;
END upgrade_tools;


--------------------------------------------------------------------
-- 21. Крафт и рынок 
--------------------------------------------------------------------

FUNCTION craft_item(
    p_session_id NUMBER,
    p_recipe_id  NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_product_id  NUMBER;
    v_product_qty NUMBER := 1; -- если в БД нет product_qty, оставляем 1
    v_energy_cost NUMBER := 5; -- дефолт (можешь подправить)
    v_product_name objects.name%TYPE;
BEGIN
    farm_game.tick_session(p_session_id);

    -- продукт рецепта
    BEGIN
        SELECT r.product_id, o.name
          INTO v_product_id, v_product_name
          FROM recipes r
          JOIN objects o ON o.object_id = r.product_id
         WHERE r.recipe_id = p_recipe_id;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RETURN 'Рецепт не найден';
    END;

    -- ингредиенты (проверка и списание)
    FOR rec IN (
        SELECT object_id AS ingredient_id,
               quantity  AS ingredient_qty
          FROM recipe_ingredients
         WHERE recipe_id = p_recipe_id
    )
    LOOP
        DECLARE
            v_have_qty NUMBER := 0;
            v_ing_name objects.name%TYPE;
        BEGIN
            -- может не быть строки в INVENTORY => NO_DATA_FOUND
            BEGIN
                SELECT quantity
                  INTO v_have_qty
                  FROM farm_resources
                 WHERE farm_id = v_farm
                   AND object_id = rec.ingredient_id
                   AND resource_kind = 'INVENTORY';
            EXCEPTION
                WHEN NO_DATA_FOUND THEN
                    v_have_qty := 0;
            END;

            IF v_have_qty < rec.ingredient_qty THEN
                SELECT name INTO v_ing_name
                  FROM objects
                 WHERE object_id = rec.ingredient_id;
                RETURN 'Недостаточно: ' || v_ing_name || ' (нужно ' || rec.ingredient_qty || ')';
            END IF;

            -- списываем ингредиент по имени (как у тебя принято в пакете)
            SELECT name INTO v_ing_name
              FROM objects
             WHERE object_id = rec.ingredient_id;

            farm_game.remove_from_inventory(v_farm, v_ing_name, rec.ingredient_qty);
        END;
    END LOOP;

    -- добавляем продукт
    farm_game.add_to_inventory(v_farm, v_product_name, v_product_qty);
    farm_game.spend_energy(p_session_id, v_energy_cost);

    RETURN 'Создано ' || v_product_qty || 'x ' || v_product_name;

EXCEPTION
    WHEN OTHERS THEN
        RETURN 'Ошибка крафта: ' || SQLERRM;
END craft_item;





-- Покупка товара
FUNCTION buy_item(
    p_session_id NUMBER,
    p_object_id  NUMBER,
    p_qty        NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_obj  objects%ROWTYPE;
    v_total_cost NUMBER;
BEGIN
    farm_game.tick_session(p_session_id);

    IF p_qty IS NULL OR p_qty <= 0 THEN
        RETURN 'Некорректное количество';
    END IF;

    BEGIN
        SELECT * INTO v_obj FROM objects WHERE object_id = p_object_id;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RETURN 'Товар не найден (object_id=' || p_object_id || ')';
    END;

    v_total_cost := NVL(v_obj.base_buy_price,0) * p_qty;

    UPDATE farms
       SET coins = coins - v_total_cost
     WHERE farm_id = v_farm AND coins >= v_total_cost;

    IF SQL%ROWCOUNT = 0 THEN
        RETURN 'Недостаточно монет';
    END IF;

    -- Добавление в инвентарь
    farm_game.add_to_inventory(v_farm, v_obj.name, p_qty);

    farm_game.spend_energy(p_session_id, 1);
    RETURN 'Куплено ' || p_qty || 'x ' || v_obj.name;

EXCEPTION
    WHEN OTHERS THEN
        RETURN 'Ошибка покупки: ' || SQLERRM;
END buy_item;


-- Продажа товара
FUNCTION sell_item(
    p_session_id NUMBER,
    p_object_id NUMBER,
    p_qty NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_obj objects%ROWTYPE;
    v_total_revenue NUMBER;
BEGIN
    farm_game.tick_session(p_session_id);
    
    SELECT * INTO v_obj FROM objects WHERE object_id = p_object_id;
    
    v_total_revenue := v_obj.base_sell_price * p_qty;

    -- Списание из инвентаря (проверка наличия внутри remove_from_inventory)
    farm_game.remove_from_inventory(v_farm, v_obj.name, p_qty);

    -- Добавление монет
    UPDATE farms
    SET coins = coins + v_total_revenue
    WHERE farm_id = v_farm;

    farm_game.spend_energy(p_session_id, 1);
    RETURN 'Продано ' || p_qty || 'x ' || v_obj.name || '. Выручка: ' || v_total_revenue;
END sell_item;

--------------------------------------------------------------------
-- 22. Дом / рейтинг 
--------------------------------------------------------------------

FUNCTION get_house_level(p_farm_id NUMBER) RETURN NUMBER
IS
    v_lvl NUMBER;
BEGIN
    SELECT MAX(building_level) INTO v_lvl
      FROM farm_buildings b
      JOIN objects o ON o.object_id = b.object_id
     WHERE b.farm_id = p_farm_id
       AND o.name LIKE 'Дом%';

    RETURN NVL(v_lvl, 1);
END get_house_level;

    
FUNCTION create_order(
    p_farm_id      NUMBER,
    p_object_id    NUMBER,
    p_qty          NUMBER,
    p_reward       NUMBER,
    p_deadline_day NUMBER
) RETURN VARCHAR2
IS
    v_id NUMBER;
BEGIN
    SELECT orders_seq.NEXTVAL INTO v_id FROM dual;

    INSERT INTO orders(
        order_id, farm_id, object_id,
        required_qty, reward_coins,
        deadline_day, status
    ) VALUES (
        v_id, p_farm_id, p_object_id,
        p_qty, p_reward,
        p_deadline_day, 'ACTIVE'
    );

    RETURN 'OK';
END create_order;



FUNCTION complete_order(
    p_session_id NUMBER,
    p_order_id   NUMBER
) RETURN VARCHAR2
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_obj_id NUMBER;
    v_qty NUMBER;
    v_reward NUMBER;
    v_name objects.name%TYPE;
BEGIN
    tick_session(p_session_id);

    SELECT object_id, required_qty, reward_coins
      INTO v_obj_id, v_qty, v_reward
      FROM orders
     WHERE order_id = p_order_id
       AND farm_id = v_farm
       AND status = 'ACTIVE'
     FOR UPDATE;

    SELECT name INTO v_name
      FROM objects
     WHERE object_id = v_obj_id;

    remove_from_inventory(v_farm, v_name, v_qty);

    UPDATE orders
       SET status = 'COMPLETED'
     WHERE order_id = p_order_id;

UPDATE farms
   SET coins = coins + v_reward
 WHERE farm_id = v_farm;

update_rating(v_farm);


    spend_energy(p_session_id, 1);
    RETURN 'OK';
END complete_order;




  PROCEDURE generate_daily_orders(p_farm_id NUMBER)
  IS
      v_day NUMBER := 1;
      v_cnt NUMBER;
      v_dummy VARCHAR2(200);
      v_egg_id   NUMBER;
      v_milk_id  NUMBER;
  BEGIN
      SELECT NVL(MAX(current_day),1)
        INTO v_day
        FROM sessions
       WHERE farm_id = p_farm_id;

      SELECT COUNT(*)
        INTO v_cnt
        FROM orders
       WHERE farm_id = p_farm_id
         AND status = 'ACTIVE';

      IF v_cnt < 2 THEN
          SELECT object_id INTO v_egg_id
            FROM objects
           WHERE name = 'Яйцо' AND object_type = 'PRODUCT';

          SELECT object_id INTO v_milk_id
            FROM objects
           WHERE name = 'Молоко' AND object_type = 'PRODUCT';

          v_dummy := create_order(p_farm_id, v_egg_id, 2, 15, v_day + 2);
          v_dummy := create_order(p_farm_id, v_milk_id, 1, 20, v_day + 2);
      END IF;
  EXCEPTION
      WHEN NO_DATA_FOUND THEN
          -- если нет Яйца/Молока в objects — просто не создаём заказы
          NULL;
  END generate_daily_orders;





-- Проверка просроченных заказов
PROCEDURE check_expired_orders(p_session_id NUMBER)
IS
    v_farm NUMBER := get_farm_id_by_session(p_session_id);
    v_day NUMBER;
BEGIN
    SELECT current_day INTO v_day
      FROM sessions
     WHERE session_id = p_session_id;

    UPDATE orders
       SET status = 'EXPIRED'
     WHERE farm_id = v_farm
       AND status = 'ACTIVE'
       AND deadline_day < v_day;
END check_expired_orders;




-- Обновление рейтинга
PROCEDURE update_rating(p_farm_id NUMBER)
IS
BEGIN
    recalc_rating(p_farm_id);
END update_rating;


PROCEDURE recalc_rating(p_farm_id NUMBER)
IS
    v_profit      NUMBER := 0;
    v_coins       NUMBER := 0;
    v_done        NUMBER := 0;
    v_exp         NUMBER := 0;

    v_user_id     NUMBER := NULL;
    v_claimed     NUMBER := 0;
    v_buildings   NUMBER := 0;
    v_animals     NUMBER := 0;
    v_days        NUMBER := 0;

    v_rating      NUMBER := 0;
BEGIN
    -- base economy
    SELECT NVL(total_profit,0), NVL(coins,0), user_id
      INTO v_profit, v_coins, v_user_id
      FROM farms
     WHERE farm_id = p_farm_id;

    -- orders impact (already used in your current formula)
    SELECT COUNT(*) INTO v_done
      FROM orders
     WHERE farm_id = p_farm_id AND status = 'COMPLETED';

    SELECT COUNT(*) INTO v_exp
      FROM orders
     WHERE farm_id = p_farm_id AND status = 'EXPIRED';

    -- quests claimed (user_quests is linked by user_id in your package)
    SELECT COUNT(*) INTO v_claimed
      FROM user_quests
     WHERE user_id = v_user_id
       AND status = 'CLAIMED';

    -- assets: buildings
    SELECT COUNT(*) INTO v_buildings
      FROM farm_buildings
     WHERE farm_id = p_farm_id;

    -- assets: animals (you store animals in farm_resources with resource_kind='ANIMAL')
    SELECT COUNT(*) INTO v_animals
      FROM farm_resources
     WHERE farm_id = p_farm_id
       AND resource_kind = 'ANIMAL';

    -- days played: take max current_day from sessions history
    SELECT NVL(MAX(current_day), 1) INTO v_days
      FROM sessions
     WHERE farm_id = p_farm_id;

    -- ✅ Final formula (assets/coins/quests + economy + orders)
    v_rating :=
          50
        + LEAST(400, TRUNC(v_profit / 20))      -- progress by profit
        + LEAST(200, TRUNC(v_coins  / 100))     -- liquid coins (soft)
        + v_claimed   * 10                      -- quests matter
        + v_buildings * 15                      -- buildings = big milestone
        + v_animals   * 8                       -- animals = steady growth
        + v_done      * 3                       -- orders bonus
        - v_exp       * 10;                     -- penalties

    v_rating := LEAST(1000, GREATEST(0, v_rating));

    UPDATE farms
       SET rating = v_rating
     WHERE farm_id = p_farm_id;
END recalc_rating;



FUNCTION sleep_day(p_session_id NUMBER)
RETURN VARCHAR2
IS
    v_status   VARCHAR2(20);
    v_old_day  NUMBER;
    v_new_day  NUMBER;
BEGIN
    -- Проверим, что сессия активна
    SELECT status, current_day
      INTO v_status, v_old_day
      FROM sessions
     WHERE session_id = p_session_id;

    IF v_status <> 'ACTIVE' THEN
        RETURN 'Сессия не активна';
    END IF;

    -- "Сон" = принудительно делаем так, будто прошли сутки
    UPDATE sessions
       SET last_activity = SYSDATE - 1
     WHERE session_id = p_session_id;

    -- Прогоняем стандартную дневную логику (рост, заказы, автополив дождём, реген энергии и т.д.)
    tick_session(p_session_id);

    SELECT current_day INTO v_new_day
      FROM sessions
     WHERE session_id = p_session_id;

    RETURN 'Сон: день ' || v_old_day || ' ? ' || v_new_day;
EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RETURN 'Сессия не найдена';
    WHEN OTHERS THEN
        RETURN SQLERRM;
END sleep_day;

FUNCTION find_spawn_near_building(
  p_farm_id     NUMBER,
  p_building_id NUMBER
) RETURN VARCHAR2
IS
  b_x NUMBER; b_y NUMBER; b_w NUMBER; b_h NUMBER;
  c_x NUMBER; c_y NUMBER;
  v_cnt NUMBER;
BEGIN
  SELECT x, y, width, height
    INTO b_x, b_y, b_w, b_h
    FROM farm_buildings
   WHERE building_id = p_building_id
     AND farm_id     = p_farm_id;

  FOR r IN 1..6 LOOP
    FOR dx IN -r..(b_w + r) LOOP
      FOR dy IN -r..(b_h + r) LOOP
        c_x := b_x + dx;
        c_y := b_y + dy;

        IF c_x BETWEEN 1 AND 40 AND c_y BETWEEN 1 AND 40 THEN

          -- не занято постройкой
          SELECT COUNT(*) INTO v_cnt
            FROM farm_buildings b
           WHERE b.farm_id = p_farm_id
             AND c_x BETWEEN b.x AND (b.x + b.width  - 1)
             AND c_y BETWEEN b.y AND (b.y + b.height - 1);

          IF v_cnt = 0 THEN
            -- не занято ресурсом/животным
            SELECT COUNT(*) INTO v_cnt
              FROM farm_resources r
             WHERE r.farm_id = p_farm_id
               AND r.x = c_x AND r.y = c_y;

            IF v_cnt = 0 THEN
              RETURN c_x || ',' || c_y;
            END IF;
          END IF;

        END IF;
      END LOOP;
    END LOOP;
  END LOOP;

  RETURN b_x || ',' || b_y;
END;



END farm_game;
/