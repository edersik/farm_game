CREATE TABLE new_bookings (
    book_ref VARCHAR2(20) PRIMARY KEY, -- Уникальный идентификатор бронирования
    book_date TIMESTAMP,               -- Дата и время бронирования
    total_amount NUMBER(10, 2)         -- Общая сумма бронирования
);

-- посадочный
CREATE TABLE new_boarding_passes (
    ticket_no VARCHAR2(20) PRIMARY KEY, -- Номер билета (ссылается на book_ref)
    flight_id NUMBER,                  -- ID рейса
    boarding_no NUMBER,                -- Номер посадочного талона
    seat_no VARCHAR2(10)               -- Номер места
);



-- Создание пакета
CREATE OR REPLACE PACKAGE FlightBookingPackage IS
    -- Функция проверки доступности места с учетом пассажира
    FUNCTION IsSeatAvailable(in_passenger_id IN VARCHAR2, in_flight_id IN NUMBER, in_seat_no IN VARCHAR2) RETURN NUMBER;

    -- Функция получения всех бронирований пассажира
    FUNCTION GetPassengerBookings(in_passenger_id IN VARCHAR2) RETURN SYS_REFCURSOR;

    -- Процедура бронирования
    PROCEDURE MakeBooking(p_passenger_id IN VARCHAR2, p_flight_id IN NUMBER, p_seat_no IN VARCHAR2)

    -- Функция получения количества доступных мест
    FUNCTION GetAvailableSeatsCount(in_flight_id IN NUMBER) RETURN NUMBER;
END FlightBookingPackage;
/



-- Создание тела пакета
CREATE OR REPLACE PACKAGE BODY FlightBookingPackage IS

    -- Модифицированная функция проверки доступности места с учетом пассажира
    FUNCTION IsSeatAvailable(in_passenger_id IN VARCHAR2, in_flight_id IN NUMBER, in_seat_no IN VARCHAR2) 
    RETURN NUMBER 
    IS
       
    END IsSeatAvailable;

    -- Функция получения всех бронирований пассажира
    FUNCTION GetPassengerBookings(in_passenger_id IN VARCHAR2) 
    RETURN SYS_REFCURSOR 
    IS
        bookings_cursor SYS_REFCURSOR;
    BEGIN
        -- Открытие курсора для получения бронирований из схемы avia
        OPEN bookings_cursor FOR
            SELECT 
                t.ticket_no, 
                f.flight_id, 
                f.departure_airport, 
                f.arrival_airport, 
                f.scheduled_departure, 
                bp.seat_no
            FROM avia.tickets t
            JOIN avia.boarding_passes bp ON t.ticket_no = bp.ticket_no
            JOIN avia.flights f ON bp.flight_id = f.flight_id
            WHERE t.passenger_id = in_passenger_id;

        RETURN bookings_cursor;
    END GetPassengerBookings;


-- Процедура бронирования
PROCEDURE MakeBooking(p_passenger_id IN VARCHAR2, p_flight_id IN NUMBER, p_seat_no IN VARCHAR2) 
IS
    v_passenger_exists NUMBER;
    v_flight_exists NUMBER;
    v_existing_booking NUMBER;
    v_existing_seat NUMBER
    v_existing_seat_new_booking NUMBER; -- Для проверки в новой таблице
    v_book_ref VARCHAR2(20);
    v_book_date TIMESTAMP := SYSTIMESTAMP;
    v_total_amount NUMBER := 100.00;
BEGIN
    -- Проверка наличия пассажира
    SELECT COUNT(*) 
    INTO v_passenger_exists 
    FROM avia.tickets 
    WHERE passenger_id = p_passenger_id;

    IF v_passenger_exists = 0 THEN
        RAISE_APPLICATION_ERROR(-20001, 'Пассажир не найден.');
    END IF;

    -- Проверка наличия рейса
    SELECT COUNT(*) 
    INTO v_flight_exists 
    FROM avia.flights 
    WHERE flight_id = p_flight_id;

    IF v_flight_exists = 0 THEN
        RAISE_APPLICATION_ERROR(-20002, 'Рейс не найден.');
    END IF;

    -- Проверка, есть ли уже бронирование у пассажира на этом рейсе
    SELECT COUNT(*)
    INTO v_existing_booking
    FROM avia.boarding_passes 
    WHERE flight_id = p_flight_id 
      AND ticket_no IN (
          SELECT ticket_no FROM avia.tickets WHERE passenger_id = p_passenger_id
      );

    IF v_existing_booking > 0 THEN
        RAISE_APPLICATION_ERROR(-20004, 'У пассажира уже есть место на этом рейсе.');
    END IF;

    -- Проверка, занято ли место другим пассажиром в старой таблице boarding_passes
    SELECT IsSeatAvailable(p_passenger_id, p_flight_id, p_seat_no)
    INTO v_existing_sea
    FROM dual;

    IF v_existing_seat > 0 THEN
        --v_existing_seat :=1;
        RAISE_APPLICATION_ERROR(-20003, 'Место уже занято другим пассажиром в основной таблице.');
    END IF;

    -- Проверка, занято ли место другим пассажиром в новой таблице new_boarding_passes
    SELECT COUNT(*)
    INTO v_existing_seat_new_booking
    FROM new_boarding_passes 
    WHERE flight_id = p_flight_id 
      AND seat_no = p_seat_no;

    IF v_existing_seat_new_booking > 0 THEN
        RAISE_APPLICATION_ERROR(-20005, 'Место уже занято (((.');
    END IF;

    -- Генерация номера бронирования
    SELECT 'B' || TO_CHAR(SYSTIMESTAMP, 'YYMMDDHH24MISSFF3') 
    INTO v_book_ref 
    FROM dual;

    -- Вставка в таблицу new_bookings (для новых бронирований)
    INSERT INTO new_bookings (book_ref, book_date, total_amount)
    VALUES (v_book_ref, v_book_date, v_total_amount);

    -- Вставка в таблицу new_boarding_passes (для посадочных талонов)
    INSERT INTO new_boarding_passes (ticket_no flight_id, boarding_no, seat_no)
    VALUES (v_book_ref, p_flight_id, 1, p_seat_no);

    -- Фиксация изменений
    COMMIT;
EXCEPTION
    WHEN OTHERS THEN
        ROLLBACK;
        RAISE;
END MakeBooking;
    -- Функция получения количества доступных мест
    FUNCTION GetAvailableSeatsCount(in_flight_id IN NUMBER) 
    RETURN NUMBER 
    IS
        v_available_seats NUMBER;
        v_flight_exists NUMBER;
    BEGIN
        -- Проверка, существует ли рейс
        SELECT COUNT(*)
        INTO v_flight_exists
        FROM avia.flights f
        WHERE f.flight_id = in_flight_id;

        IF v_flight_exists = 0 THEN
            -- Если рейс не найден, выбрасываем исключение
            RAISE_APPLICATION_ERROR(-20004, 'Рейс с указанным ID не найден.');
        END IF;

        -- Подсчет количества доступных мест для рейса, учитывая aircraft_code
        SELECT COUNT(*)
        INTO v_available_seats
        FROM avia.seats s
        JOIN avia.aircrafts_data a ON s.aircraft_code = a.aircraft_code
        JOIN avia.flights f ON a.aircraft_code = f.aircraft_code
        WHERE f.flight_id = in_flight_id
          AND NOT EXISTS (
              SELECT 1
              FROM avia.boarding_passes bp
              WHERE bp.flight_id = in_flight_id
              AND bp.seat_no = s.seat_no
          );

        RETURN v_available_seats;
    END GetAvailableSeatsCount;

END FlightBookingPackage;
