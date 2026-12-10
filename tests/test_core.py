import os
import tempfile
import unittest
from unittest.mock import patch

import database


class DatabaseCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test.db")
        self.db_patch = patch.object(database, "DB_FILE", self.db_path)
        self.db_patch.start()
        database.init_db()
        with patch.dict(os.environ, {"OWNER_MAX_USER_ID": "100"}, clear=False):
            self.owner = database.get_or_create_max_user("100")
        self.user = database.get_or_create_max_user("200")

    def tearDown(self):
        self.db_patch.stop()
        self.tmp.cleanup()

    def test_channel_binding_has_single_owner(self):
        self.assertTrue(database.bind_max_channel_to_user("100", 555))
        database.update_user_field(self.owner, "autopilot_enabled", 1)
        self.assertTrue(database.bind_max_channel_by_username(self.user, 555))
        self.assertIsNone(database.get_user_data(self.owner)["channel_id"])
        self.assertEqual(database.get_user_data(self.user)["channel_id"], "555")
        self.assertEqual(database.get_user_data(self.owner)["autopilot_enabled"], 0)


    def test_private_owner_chat_can_link_only_the_existing_owner_account(self):
        import sqlite3
        # Clear the fixture owner's configured role so the test has exactly
        # one legacy owner account to claim.
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE users SET role='user' WHERE username=?", (self.owner,))
        self.assertTrue(database.create_user("legacy-owner", "safe-password"))
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE users SET role='owner' WHERE username='legacy-owner'")
        placeholder = database.get_or_create_max_user("600")
        self.assertEqual(database.get_user_data(placeholder)["role"], "user")
        self.assertEqual(database.claim_existing_owner_for_max_user("600"), "legacy-owner")
        self.assertEqual(database.get_user_data("legacy-owner")["max_user_id"], "600")
        self.assertEqual(database.get_user_data("legacy-owner")["role"], "owner")
        self.assertIsNone(database.get_user_data(placeholder)["max_user_id"])

    def test_owner_claim_refuses_ambiguous_multiple_owner_accounts(self):
        import sqlite3
        self.assertTrue(database.create_user("legacy-owner-a", "safe-password"))
        self.assertTrue(database.create_user("legacy-owner-b", "safe-password"))
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE users SET role='owner' WHERE username IN ('legacy-owner-a','legacy-owner-b')")
        self.assertIsNone(database.claim_existing_owner_for_max_user("601"))

    def test_user_exists_distinguishes_missing_account_from_bad_password(self):
        self.assertFalse(database.user_exists("missing-account"))
        self.assertTrue(database.create_user("known-account", "correct-password"))
        self.assertTrue(database.user_exists("known-account"))
        self.assertFalse(database.check_user("known-account", "wrong-password"))

    def test_legacy_account_can_claim_only_an_unused_max_placeholder(self):
        placeholder = database.get_or_create_max_user("300")
        self.assertTrue(database.create_user("legacy-user", "correct-password"))
        self.assertTrue(database.link_legacy_user_to_max("legacy-user", "300"))
        self.assertEqual(database.get_or_create_max_user("300"), "legacy-user")
        self.assertIsNone(database.get_user_data(placeholder)["max_user_id"])
        self.assertEqual(database.get_user_data("legacy-user")["max_user_id"], "300")

    def test_legacy_account_cannot_take_over_max_identity_with_existing_data(self):
        placeholder = database.get_or_create_max_user("400")
        database.save_published_post(placeholder, "555", "Topic", "Published content")
        self.assertTrue(database.create_user("legacy-user-2", "correct-password"))
        self.assertFalse(database.link_legacy_user_to_max("legacy-user-2", "400"))
        self.assertEqual(database.get_or_create_max_user("400"), placeholder)
        self.assertIsNone(database.get_user_data("legacy-user-2")["max_user_id"])

    def test_legacy_account_cannot_overwrite_max_placeholder_preferences(self):
        placeholder = database.get_or_create_max_user("401")
        database.update_user_field(placeholder, "channel_theme", "Технологии")
        self.assertTrue(database.create_user("legacy-user-3", "correct-password"))
        self.assertFalse(database.link_legacy_user_to_max("legacy-user-3", "401"))
        self.assertEqual(database.get_or_create_max_user("401"), placeholder)

    def test_legacy_user_cannot_inherit_owner_role_from_placeholder(self):
        with patch.dict(os.environ, {"OWNER_MAX_USER_ID": "500", "OWNER_USERNAME": ""}, clear=False):
            owner_placeholder = database.get_or_create_max_user("500")
            self.assertEqual(database.get_user_data(owner_placeholder)["role"], "owner")
            self.assertTrue(database.create_user("legacy-owner-claim", "safe-password"))
            self.assertFalse(database.link_legacy_user_to_max("legacy-owner-claim", "500"))
            self.assertEqual(database.get_or_create_max_user("500"), owner_placeholder)
            self.assertEqual(database.get_user_data("legacy-owner-claim")["role"], "user")

    def test_verified_legacy_owner_link_demotes_detached_placeholder(self):
        with patch.dict(os.environ, {"OWNER_MAX_USER_ID": "501", "OWNER_USERNAME": ""}, clear=False):
            owner_placeholder = database.get_or_create_max_user("501")
            self.assertTrue(database.create_user("legacy-owner", "safe-password"))
            import sqlite3
            conn = sqlite3.connect(self.db_path)
            try:
                conn.execute("UPDATE users SET role='owner' WHERE username='legacy-owner'")
                conn.commit()
            finally:
                conn.close()
            self.assertTrue(database.link_legacy_user_to_max("legacy-owner", "501"))
            self.assertEqual(database.get_user_data("legacy-owner")["role"], "owner")
            self.assertEqual(database.get_user_data("legacy-owner")["max_user_id"], "501")
            self.assertEqual(database.get_user_data(owner_placeholder)["role"], "user")
            self.assertIsNone(database.get_user_data(owner_placeholder)["max_user_id"])

    def test_legacy_account_link_moves_only_unused_max_placeholder(self):
        self.assertTrue(database.create_user("legacy-user", "legacy-password"))
        self.assertTrue(database.link_legacy_user_to_max("legacy-user", "200"))
        self.assertEqual(database.get_user_data("legacy-user")["max_user_id"], "200")
        self.assertIsNone(database.get_user_data(self.user)["max_user_id"])

    def test_legacy_account_link_refuses_placeholder_with_custom_settings(self):
        self.assertTrue(database.create_user("legacy-user", "legacy-password"))
        database.update_user_field(self.user, "channel_theme", "Технологии")
        self.assertFalse(database.link_legacy_user_to_max("legacy-user", "200"))
        self.assertEqual(database.get_user_data(self.user)["max_user_id"], "200")
        self.assertIsNone(database.get_user_data("legacy-user")["max_user_id"])

    def test_legacy_link_never_promotes_regular_account_from_owner_placeholder(self):
        self.assertTrue(database.create_user("legacy-user", "legacy-password"))
        self.assertFalse(database.link_legacy_user_to_max("legacy-user", "100"))
        self.assertEqual(database.get_user_data("legacy-user")["role"], "user")
        self.assertEqual(database.get_user_data(self.owner)["max_user_id"], "100")

    def test_owner_role_is_not_granted_by_a_hardcoded_username(self):
        self.assertTrue(database.create_user("maksimkhmelev", "safe-test-password"))
        self.assertEqual(database.get_user_data("maksimkhmelev")["role"], "user")

    def test_payment_application_requires_exact_active_plan_and_is_idempotent(self):
        self.assertFalse(database.record_payment("test", "bad-amount", self.user, 2000, "start"))
        self.assertFalse(database.record_payment("test", "bad-plan", self.user, 299, "unknown"))
        self.assertTrue(database.record_payment("test", "payment-1", self.user, 299, "start"))
        first = database.get_user_data(self.user)["paid_until"]
        self.assertFalse(database.record_payment("test", "payment-1", self.user, 299, "start"))
        self.assertEqual(database.get_user_data(self.user)["paid_until"], first)

    def test_ad_requests_can_be_moderated_once(self):
        database.create_ad_request(self.user, "Тестовая рекламная заявка")
        pending = database.get_pending_ads()
        self.assertEqual(len(pending), 1)
        ad_id = pending[0][0]
        self.assertTrue(database.reject_ad(ad_id))
        self.assertFalse(database.reject_ad(ad_id))
        database.create_ad_request(self.user, "Вторая рекламная заявка")
        second_id = database.get_pending_ads()[0][0]
        self.assertTrue(database.approve_ad(second_id))
        self.assertFalse(database.approve_ad(second_id))
        approved = database.get_approved_ads()
        self.assertEqual(len(approved), 1)
        self.assertEqual(approved[0][2], "Вторая рекламная заявка")

    def test_follower_snapshots_track_daily_growth_without_duplicate_rows(self):
        database.record_follower_snapshot(self.user, 100, "2026-12-01")
        database.record_follower_snapshot(self.user, 110, "2026-12-01")
        database.record_follower_snapshot(self.user, 125, "2026-12-08")
        growth = database.get_follower_growth(self.user)
        self.assertEqual(growth["previous"], 110)
        self.assertEqual(growth["current"], 125)
        self.assertEqual(growth["delta"], 15)
        self.assertEqual(growth["days"], 7)

    def test_channel_metrics_use_only_observed_view_counts(self):
        database.save_published_post(self.user, "555", "Первый", "Текст", response={"message": {"stat": {"views": 100}}})
        database.save_published_post(self.user, "555", "Второй", "Текст", response={"message": {}})
        metrics = database.get_autopilot_metrics(self.user)
        self.assertEqual(metrics["published"], 2)
        self.assertEqual(metrics["views_total"], 100)
        self.assertEqual(metrics["posts_with_views"], 1)
        self.assertEqual(metrics["views_average"], 100.0)

    def test_autopost_slot_is_idempotent(self):
        self.assertTrue(database.claim_autopost_slot(self.user, "2026-12-10", "09:00"))
        self.assertFalse(database.claim_autopost_slot(self.user, "2026-12-10", "09:00"))
        database.finish_autopost_slot(self.user, "2026-12-10", "09:00", True)
        self.assertFalse(database.claim_autopost_slot(self.user, "2026-12-10", "09:00"))

    def test_webhook_event_deduplication_and_crash_recovery(self):
        self.assertTrue(database.claim_webhook_event("event-1"))
        self.assertFalse(database.claim_webhook_event("event-1"))
        database.finish_webhook_event("event-1", False)
        self.assertTrue(database.claim_webhook_event("event-1"))
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("UPDATE webhook_events SET created_at='2000-01-01T00:00:00' WHERE event_key='event-1'")
            conn.commit()
        finally:
            conn.close()
        self.assertTrue(database.claim_webhook_event("event-1"))
        database.finish_webhook_event("event-1", True)
        self.assertFalse(database.claim_webhook_event("event-1"))

    def test_user_field_updates_are_whitelisted(self):
        with self.assertRaises(ValueError):
            database.update_user_field(self.user, "role", "owner")
        database.update_user_field(self.user, "channel_theme", "Технологии")
        database.update_user_field(self.user, "content_pillars", "Новости, инструкции")
        database.update_user_field(self.user, "avoid_topics", "Непроверенные слухи")
        database.update_user_field(self.user, "preferred_tone", "Дружелюбный экспертный")
        database.update_user_field(self.user, "ad_rates", "Пост — 1500 ₽")
        database.update_user_field(self.user, "ad_contact", "@channel_owner")
        user = database.get_user_data(self.user)
        self.assertEqual(user["channel_theme"], "Технологии")
        self.assertEqual(user["content_pillars"], "Новости, инструкции")
        self.assertEqual(user["avoid_topics"], "Непроверенные слухи")
        self.assertEqual(user["preferred_tone"], "Дружелюбный экспертный")
        self.assertEqual(user["ad_rates"], "Пост — 1500 ₽")
        self.assertEqual(user["ad_contact"], "@channel_owner")

    def test_long_term_objective_persists_and_review_is_weekly(self):
        database.set_channel_objective(self.user, "Миллион подписчиков", target_followers=1_000_000)
        objective = database.get_channel_objective(self.user)
        self.assertEqual(objective["target_followers"], 1_000_000)
        self.assertEqual(objective["status"], "active")
        database.update_objective_current_followers(self.user, 1234)
        database.set_channel_objective(self.user, "Получать 100 заявок в месяц")
        changed = database.get_channel_objective(self.user)
        self.assertIsNone(changed["target_followers"])
        self.assertIsNone(changed["current_followers"])
        database.set_channel_objective(self.user, "Миллион подписчиков", target_followers=1_000_000)
        database.save_objective_strategy(self.user, "Тестировать короткие разборы и вопросы аудитории")
        self.assertIn("короткие разборы", database.get_channel_objective(self.user)["strategy_note"])
        self.assertIn(self.user, database.get_all_active_objective_users())
        self.assertTrue(database.claim_objective_review(self.user))
        self.assertFalse(database.claim_objective_review(self.user))
        database.release_objective_review(self.user)
        self.assertFalse(database.claim_objective_review(self.user))
        # Simulate the retry cooldown having elapsed.
        import sqlite3
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("UPDATE channel_objectives SET next_review_at='2000-01-01T00:00:00' WHERE username=?", (self.user,))
            conn.commit()
        finally:
            conn.close()
        self.assertTrue(database.claim_objective_review(self.user))

    def test_russian_follower_target_parsing(self):
        self.assertEqual(database.parse_follower_target("Хочу миллион подписчиков"), 1_000_000)
        self.assertEqual(database.parse_follower_target("100 тысяч подписчиков"), 100_000)
        self.assertEqual(database.parse_follower_target("1,5 млн подписчиков"), 1_500_000)
        self.assertEqual(database.parse_follower_target("2500 подписчиков"), 2500)
        self.assertIsNone(database.parse_follower_target("Хочу больше читателей"))

    def test_broadcast_targets_are_max_ids_not_local_usernames(self):
        self.assertEqual(set(database.get_all_max_user_ids()), {"100", "200"})

    def test_post_quality_gate_detects_near_duplicate_publications(self):
        from handlers.autopilot import is_duplicate_post
        original = ("Подробный полезный разбор для подписчиков. " * 18).strip()
        self.assertTrue(is_duplicate_post(original, [{"content": original}]))
        self.assertFalse(is_duplicate_post(original, [{"content": "Совершенно другая тема и другой материал. " * 18}]))
        self.assertFalse(is_duplicate_post("Короткий текст", [{"content": "Короткий текст"}]))

    def test_image_upload_accepts_only_trusted_https_provider_urls(self):
        from services.max_service import is_trusted_image_url
        self.assertTrue(is_trusted_image_url("https://image.pollinations.ai/prompt/test?width=1024"))
        self.assertFalse(is_trusted_image_url("http://image.pollinations.ai/prompt/test"))
        self.assertFalse(is_trusted_image_url("https://example.com/image.jpg"))
        self.assertFalse(is_trusted_image_url("https://image.pollinations.ai.evil.example/image.jpg"))
        self.assertFalse(is_trusted_image_url("https://user@image.pollinations.ai/image.jpg"))

    def test_analytics_never_returns_fake_demo_counts(self):
        import asyncio
        from services.analytics import get_channel_basic_stats, get_full_analytics
        stats = asyncio.run(get_channel_basic_stats("123"))
        full = asyncio.run(get_full_analytics())
        self.assertFalse(stats["available"])
        self.assertIsNone(stats["subscribers"])
        self.assertFalse(full["available"])
        self.assertIsNone(full["total_users"])


class YooKassaAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_checkout_refuses_missing_merchant_configuration(self):
        from services import yookassa_service
        with patch.object(yookassa_service, "YOOKASSA_SHOP_ID", ""), patch.object(yookassa_service, "YOOKASSA_SECRET_KEY", ""):
            with self.assertRaises(RuntimeError):
                await yookassa_service.create_checkout(
                    username="user", max_user_id="123",
                    plan={"code": "start", "title": "Старт", "price_rub": 299},
                )

    async def test_checkout_rejects_missing_user_identity_and_free_plan(self):
        from services import yookassa_service
        with patch.object(yookassa_service, "YOOKASSA_SHOP_ID", "shop"), patch.object(yookassa_service, "YOOKASSA_SECRET_KEY", "secret"):
            with self.assertRaises(ValueError):
                await yookassa_service.create_checkout(
                    username="", max_user_id="123",
                    plan={"code": "start", "title": "Старт", "price_rub": 299},
                )
            with self.assertRaises(ValueError):
                await yookassa_service.create_checkout(
                    username="user", max_user_id="123",
                    plan={"code": "free", "title": "Бесплатный", "price_rub": 0},
                )


class CommandAccessTests(unittest.TestCase):
    def test_owner_commands_are_checked_with_arguments_and_bot_suffix(self):
        from services.command_access import is_owner_only_command
        self.assertTrue(is_owner_only_command("/finance"))
        self.assertTrue(is_owner_only_command("/finance report"))
        self.assertTrue(is_owner_only_command("/broadcast@ai_blogger всем привет"))
        self.assertTrue(is_owner_only_command("/bind_tg @channel"))
        self.assertTrue(is_owner_only_command("/approve_ad_123"))
        self.assertFalse(is_owner_only_command("/bind_max"))
        self.assertFalse(is_owner_only_command("/post"))
        self.assertFalse(is_owner_only_command("обычное сообщение"))

    def test_owner_only_persisted_states_are_rejected_for_regular_users(self):
        from services.command_access import is_owner_only_state
        self.assertTrue(is_owner_only_state("waiting_for_ai_rule"))
        self.assertTrue(is_owner_only_state("waiting_for_broadcast"))
        self.assertTrue(is_owner_only_state("waiting_for_bind_tg"))
        self.assertTrue(is_owner_only_state("waiting_for_bind_vk"))
        self.assertTrue(is_owner_only_state("waiting_for_ticket_reply_42"))
        self.assertFalse(is_owner_only_state("waiting_for_bind_max"))
        self.assertFalse(is_owner_only_state("waiting_for_topic"))

if __name__ == "__main__":
    unittest.main()

class ProviderAndBackupTests(unittest.TestCase):
    def test_payment_provider_can_be_disabled_without_credentials(self):
        from services import payment_gateway
        with patch.dict(os.environ, {"PAYMENT_PROVIDER": "none"}, clear=False):
            self.assertEqual(payment_gateway.selected_provider(), "none")
            self.assertFalse(payment_gateway.is_configured())

    def test_payment_provider_auto_selects_only_configured_provider(self):
        from services import payment_gateway
        with patch.dict(os.environ, {"PAYMENT_PROVIDER": "auto"}, clear=False), \
             patch("services.payment_gateway.YOOKASSA_SHOP_ID", ""), \
             patch("services.payment_gateway.YOOKASSA_SECRET_KEY", ""):
            self.assertEqual(payment_gateway.selected_provider(), "none")

    def test_backup_service_creates_integrity_checked_sqlite_copy(self):
        from services import backup_service
        import tempfile, sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            source_path = os.path.join(tmp, "source.db")
            conn = sqlite3.connect(source_path)
            conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
            conn.execute("INSERT INTO users(name) VALUES('test-user')")
            conn.commit(); conn.close()
            with patch.object(backup_service, "DB_FILE", source_path), \
                 patch.object(backup_service, "DATA_DIR", tmp):
                result = backup_service.create_database_backup()
                self.assertTrue(os.path.isfile(result["local_path"]))
                conn = sqlite3.connect(result["local_path"])
                try:
                    self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(conn.execute("SELECT name FROM users").fetchone()[0], "test-user")
                finally:
                    conn.close()
