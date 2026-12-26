import change_stock as c


def test_a_step_green_in_another_row_is_no_red():
    assert c.reds([("a", [[100, "T:x"], [0, "T:y"]]), ("b", [[0, "T:x"]])]) == {}


def test_a_stopped_row_is_no_red_and_a_real_one_names_its_row():
    assert c.reds([("a", [[143, "T:x"], [137, "T:z"]]), ("b", [[101, "T:y"]])]) == {"T:y": (101, "b")}


def test_the_lane_comes_from_head_or_whole_number():
    n = ["l12-x-5b4f397755.bundle", "l12-y-5b4f397755.READY", "l4-TO-L6-20748.md", "l9-120748.md", "CUT-20748.md"]
    assert c.lane(n, "cc61c6f5" + "0" * 32, 20748) == "L12,L4" and c.lane([], "0" * 40, 1) == "?"


def test_a_file_shared_by_three_is_named_once_per_change():
    assert c.shared({1: ["a", "a"], 2: ["a", "b"], 3: ["a", "b"]}) == [("a", 3)]


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"): v(); print("ok", k)
