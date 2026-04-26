import psycopg2
import csv
import json
from connect import connect


def show_contacts():
    conn = connect()
    cur = conn.cursor()

    cur.execute("""
        SELECT c.id,
               COALESCE(c.first_name, c.username) AS name,
               c.email,
               c.birthday,
               g.name,
               c.created_at
        FROM contacts c
        LEFT JOIN groups g ON c.group_id = g.id
        ORDER BY c.id;
    """)

    rows = cur.fetchall()

    for row in rows:
        print(row)

    cur.close()
    conn.close()


def filter_by_group():
    group_name = input("Enter group name: ")

    conn = connect()
    cur = conn.cursor()

    cur.execute("""
        SELECT COALESCE(c.first_name, c.username), c.email, c.birthday, g.name
        FROM contacts c
        JOIN groups g ON c.group_id = g.id
        WHERE g.name ILIKE %s;
    """, (group_name,))

    for row in cur.fetchall():
        print(row)

    cur.close()
    conn.close()


def search_by_email():
    email = input("Enter email part: ")

    conn = connect()
    cur = conn.cursor()

    cur.execute("""
        SELECT COALESCE(first_name, username), email, birthday
        FROM contacts
        WHERE email ILIKE %s;
    """, (f"%{email}%",))

    for row in cur.fetchall():
        print(row)

    cur.close()
    conn.close()


def sort_contacts():
    print("Sort by: name / birthday / created_at")
    field = input("Choose: ")

    allowed = {
        "name": "COALESCE(first_name, username)",
        "birthday": "birthday",
        "created_at": "created_at"
    }

    if field not in allowed:
        print("Wrong field")
        return

    conn = connect()
    cur = conn.cursor()

    query = f"""
        SELECT COALESCE(first_name, username), email, birthday, created_at
        FROM contacts
        ORDER BY {allowed[field]};
    """

    cur.execute(query)

    for row in cur.fetchall():
        print(row)

    cur.close()
    conn.close()


def paginated_navigation():
    limit = 5
    offset = 0

    conn = connect()
    cur = conn.cursor()

    while True:
        cur.execute("""
            SELECT id, COALESCE(first_name, username), email, birthday
            FROM contacts
            ORDER BY id
            LIMIT %s OFFSET %s;
        """, (limit, offset))

        rows = cur.fetchall()

        print("\n--- PAGE ---")
        for row in rows:
            print(row)

        command = input("next / prev / quit: ")

        if command == "next":
            offset += limit
        elif command == "prev":
            offset = max(0, offset - limit)
        elif command == "quit":
            break
        else:
            print("Wrong command")

    cur.close()
    conn.close()


def export_to_json():
    filename = input("Enter JSON filename: ")

    conn = connect()
    cur = conn.cursor()

    cur.execute("""
        SELECT c.id,
               COALESCE(c.first_name, c.username) AS name,
               c.email,
               c.birthday,
               g.name AS group_name
        FROM contacts c
        LEFT JOIN groups g ON c.group_id = g.id;
    """)

    contacts = []

    for contact in cur.fetchall():
        contact_id, name, email, birthday, group_name = contact

        cur.execute("""
            SELECT phone, type
            FROM phones
            WHERE contact_id = %s;
        """, (contact_id,))

        phones = cur.fetchall()

        contacts.append({
            "name": name,
            "email": email,
            "birthday": str(birthday) if birthday else None,
            "group": group_name,
            "phones": [
                {"phone": p[0], "type": p[1]} for p in phones
            ]
        })

    with open(filename, "w", encoding="utf-8") as file:
        json.dump(contacts, file, indent=4, ensure_ascii=False)

    print("Export completed")

    cur.close()
    conn.close()


def import_from_json():
    filename = input("Enter JSON filename: ")

    with open(filename, "r", encoding="utf-8") as file:
        contacts = json.load(file)

    conn = connect()
    cur = conn.cursor()

    for contact in contacts:
        name = contact["name"]
        email = contact.get("email")
        birthday = contact.get("birthday")
        group_name = contact.get("group", "Other")

        cur.execute("SELECT id FROM contacts WHERE first_name = %s OR username = %s", (name, name))
        existing = cur.fetchone()

        if existing:
            choice = input(f"{name} exists. skip or overwrite? ")

            if choice == "skip":
                continue

            if choice == "overwrite":
                contact_id = existing[0]
                cur.execute("""
                    INSERT INTO groups(name)
                    VALUES (%s)
                    ON CONFLICT (name) DO NOTHING;
                """, (group_name,))

                cur.execute("SELECT id FROM groups WHERE name = %s", (group_name,))
                group_id = cur.fetchone()[0]

                cur.execute("""
                    UPDATE contacts
                    SET email = %s, birthday = %s, group_id = %s
                    WHERE id = %s;
                """, (email, birthday, group_id, contact_id))

                cur.execute("DELETE FROM phones WHERE contact_id = %s", (contact_id,))
        else:
            cur.execute("""
                INSERT INTO groups(name)
                VALUES (%s)
                ON CONFLICT (name) DO NOTHING;
            """, (group_name,))

            cur.execute("SELECT id FROM groups WHERE name = %s", (group_name,))
            group_id = cur.fetchone()[0]

            cur.execute("""
                INSERT INTO contacts(first_name, email, birthday, group_id)
                VALUES (%s, %s, %s, %s)
                RETURNING id;
            """, (name, email, birthday, group_id))

            contact_id = cur.fetchone()[0]

        for phone in contact.get("phones", []):
            cur.execute("""
                INSERT INTO phones(contact_id, phone, type)
                VALUES (%s, %s, %s);
            """, (contact_id, phone["phone"], phone["type"]))

    conn.commit()
    print("Import completed")

    cur.close()
    conn.close()


def import_csv_extended():
    filename = input("Enter CSV filename: ")

    conn = connect()
    cur = conn.cursor()

    with open(filename, "r", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            name = row["name"]
            email = row["email"]
            birthday = row["birthday"]
            group_name = row["group"]
            phone = row["phone"]
            phone_type = row["phone_type"]

            cur.execute("""
                INSERT INTO groups(name)
                VALUES (%s)
                ON CONFLICT (name) DO NOTHING;
            """, (group_name,))

            cur.execute("SELECT id FROM groups WHERE name = %s", (group_name,))
            group_id = cur.fetchone()[0]

            cur.execute("""
                INSERT INTO contacts(first_name, email, birthday, group_id)
                VALUES (%s, %s, %s, %s)
                RETURNING id;
            """, (name, email, birthday, group_id))

            contact_id = cur.fetchone()[0]

            cur.execute("""
                INSERT INTO phones(contact_id, phone, type)
                VALUES (%s, %s, %s);
            """, (contact_id, phone, phone_type))

    conn.commit()
    print("CSV import completed")

    cur.close()
    conn.close()


def add_phone_console():
    name = input("Contact name: ")
    phone = input("Phone: ")
    phone_type = input("Type home/work/mobile: ")

    conn = connect()
    cur = conn.cursor()

    cur.execute("CALL add_phone(%s, %s, %s);", (name, phone, phone_type))

    conn.commit()
    print("Phone added")

    cur.close()
    conn.close()


def move_group_console():
    name = input("Contact name: ")
    group = input("New group: ")

    conn = connect()
    cur = conn.cursor()

    cur.execute("CALL move_to_group(%s, %s);", (name, group))

    conn.commit()
    print("Group changed")

    cur.close()
    conn.close()


def search_all_fields():
    query = input("Search: ")

    conn = connect()
    cur = conn.cursor()

    cur.execute("SELECT * FROM search_contacts(%s);", (query,))

    for row in cur.fetchall():
        print(row)

    cur.close()
    conn.close()


def menu():
    while True:
        print("""
1. Show contacts
2. Filter by group
3. Search by email
4. Sort contacts
5. Pagination
6. Export to JSON
7. Import from JSON
8. Import CSV extended
9. Add phone
10. Move to group
11. Search all fields
0. Exit
""")

        choice = input("Choose: ")

        if choice == "1":
            show_contacts()
        elif choice == "2":
            filter_by_group()
        elif choice == "3":
            search_by_email()
        elif choice == "4":
            sort_contacts()
        elif choice == "5":
            paginated_navigation()
        elif choice == "6":
            export_to_json()
        elif choice == "7":
            import_from_json()
        elif choice == "8":
            import_csv_extended()
        elif choice == "9":
            add_phone_console()
        elif choice == "10":
            move_group_console()
        elif choice == "11":
            search_all_fields()
        elif choice == "0":
            break
        else:
            print("Wrong choice")


if __name__ == "__main__":
    menu()