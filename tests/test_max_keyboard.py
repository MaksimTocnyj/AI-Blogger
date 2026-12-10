import unittest

from services.max_service import build_keyboard


class MaxKeyboardTests(unittest.TestCase):
    def test_builds_regular_rows(self):
        result = build_keyboard([
            [{"text": "Обычный", "callback_data": "/mode_normal"}],
            [{"text": "Мат", "callback_data": "/mode_swear"}],
        ])
        self.assertEqual(
            result["attachments"][0]["payload"]["buttons"],
            [
                [{"type": "callback", "text": "Обычный", "payload": "/mode_normal"}],
                [{"type": "callback", "text": "Мат", "payload": "/mode_swear"}],
            ],
        )

    def test_flattens_nested_back_button_row(self):
        back_button = [[{"text": "В меню", "callback_data": "/menu"}]]
        result = build_keyboard([
            [{"text": "Согласен", "callback_data": "/agree_swear"}],
            back_button,
        ])
        self.assertEqual(
            result["attachments"][0]["payload"]["buttons"],
            [
                [{"type": "callback", "text": "Согласен", "payload": "/agree_swear"}],
                [{"type": "callback", "text": "В меню", "payload": "/menu"}],
            ],
        )

    def test_skips_malformed_buttons_without_crashing(self):
        result = build_keyboard([
            [{"text": "OK", "callback_data": "/ok"}, {"text": "broken"}],
            "not-a-row",
        ])
        self.assertEqual(len(result["attachments"][0]["payload"]["buttons"]), 1)
        self.assertEqual(result["attachments"][0]["payload"]["buttons"][0][0]["payload"], "/ok")

    def test_empty_keyboard_returns_none(self):
        self.assertIsNone(build_keyboard([]))


if __name__ == "__main__":
    unittest.main()
