rooms = {}


def create_room(room_code, host_name):
    rooms[room_code] = {
        "host": host_name,
        "participants": [host_name],
        "is_active": True,
    }


def join_room(room_code, name):
    if room_code not in rooms or not rooms[room_code]["is_active"]:
        return False
    rooms[room_code]["participants"].append(name)
    return True


def get_room(room_code):
    return rooms.get(room_code)


def end_room(room_code):
    if room_code in rooms:
        rooms[room_code]["is_active"] = False
