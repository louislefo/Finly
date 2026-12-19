from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.user import User
from app.services.sync_service import sync_service
from app.services.snapshot_service import create_snapshot
from app.services.crypto_sync_service import sync_all_user_crypto_addresses

scheduler = AsyncIOScheduler()


async def scheduled_bank_sync():
    db = SessionLocal()
    try:
        active_users = db.query(User).filter(User.auto_sync_enabled == True).all()
        if not active_users:
            print("[Scheduler] Automatic bank sync inactive (disabled in user settings).")
            return

        for u in active_users:
            print(f"[Scheduler] Running automatic bank sync for {u.email} (interval: {u.sync_interval_hours}h)...")
            res = await sync_service.sync_all_active_accounts(db, user_id=u.id)
            print(f"[Scheduler] Sync result for {u.email}: {res}")
    except Exception as e:
        print(f"[Scheduler] Error during automatic bank sync: {str(e)}")
    finally:
        db.close()


async def scheduled_daily_net_worth_snapshot():
    db = SessionLocal()
    try:
        users = db.query(User).filter(User.is_active == True).all()
        for u in users:
            create_snapshot(db, user_id=u.id, deduplicate_today=True)
        print(f"[Scheduler] Captured daily net worth snapshots for {len(users)} active user(s).")
    except Exception as e:
        print(f"[Scheduler] Error capturing daily net worth snapshots: {str(e)}")
    finally:
        db.close()


async def scheduled_crypto_wallet_sync():
    db = SessionLocal()
    try:
        users = db.query(User).filter(User.is_active == True).all()
        for u in users:
            summary = await sync_all_user_crypto_addresses(db, user_id=u.id)
            if summary["total_addresses"] > 0:
                print(
                    f"[Scheduler] Crypto sync for {u.email}: "
                    f"{summary['addresses_synced']}/{summary['total_addresses']} wallets synced."
                )
    except Exception as e:
        print(f"[Scheduler] Error during scheduled crypto sync: {str(e)}")
    finally:
        db.close()


def start_scheduler():
    interval_hours = settings.SYNC_INTERVAL_HOURS
    scheduler.add_job(
        scheduled_bank_sync,
        "interval",
        hours=interval_hours,
        id="bank_sync_job",
        replace_existing=True,
    )
    scheduler.add_job(
        scheduled_daily_net_worth_snapshot,
        "cron",
        hour=23,
        minute=55,
        id="daily_net_worth_snapshot_job",
        replace_existing=True,
    )
    scheduler.add_job(
        scheduled_crypto_wallet_sync,
        "interval",
        hours=6,
        id="crypto_wallet_sync_job",
        replace_existing=True,
    )
    scheduler.start()
    print("[Scheduler] Scheduler started (bank sync, daily net worth snapshots, crypto wallet sync).")


def shutdown_scheduler():
    scheduler.shutdown()
