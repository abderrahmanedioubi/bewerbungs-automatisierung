"""
Dioubi Cannon CLI — Command-line interface for the mass application pipeline.

Usage:
    python cannon.py serve          Start the web dashboard (default: http://localhost:8000)
    python cannon.py harvest        Scrape job boards for new listings
    python cannon.py classify       Auto-classify all unclassified jobs
    python cannon.py generate       Generate cover letters for all approved jobs
    python cannon.py stats          Show current pipeline statistics
"""
import sys
import asyncio
import uvicorn


def cmd_serve():
    """Start the FastAPI web server."""
    from database.db import init_db
    init_db()
    print("\nDIOUBI CANNON -- Starting server...")
    print("   Dashboard: http://localhost:8000")
    print("   API Docs:  http://localhost:8000/docs")
    print("   Press Ctrl+C to stop\n")
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)


def cmd_harvest():
    """Scrape job boards."""
    from database.db import init_db
    from services.scraper import scrape_ausbildung_de
    init_db()

    print("\nHARVESTING -- Scraping job boards...\n")

    async def run():
        count = await scrape_ausbildung_de(max_pages=5)
        print(f"\n[OK] Found {count} new jobs!")

    asyncio.run(run())


def cmd_classify():
    """Auto-classify all unclassified jobs."""
    from database.db import init_db, get_jobs, update_job
    from services.classifier import classify_jobs_batch
    init_db()

    jobs = get_jobs()
    unclassified = [j for j in jobs if not j.get("specialty")]
    print(f"\nCLASSIFYING -- {len(unclassified)} jobs to classify...\n")

    async def run():
        results = await classify_jobs_batch(unclassified)
        for job_id, specialty in results.items():
            update_job(job_id, specialty=specialty)
            print(f"   [{specialty.upper()}] Job #{job_id}")
        print(f"\n[OK] Classified {len(results)} jobs!")

    asyncio.run(run())


def cmd_generate():
    """Generate cover letters for all approved jobs."""
    from database.db import init_db, get_jobs
    from services.generator import generate_batch
    init_db()

    jobs = get_jobs(status="approved")
    print(f"\nGENERATING -- {len(jobs)} approved jobs...\n")

    async def run():
        job_ids = [j["id"] for j in jobs]
        results = await generate_batch(job_ids)
        success = sum(1 for r in results if r["success"])
        failed = sum(1 for r in results if not r["success"])
        print(f"\n[OK] Generated: {success}")
        if failed:
            print(f"[FAIL] Failed: {failed}")
            for r in results:
                if not r["success"]:
                    print(f"   Job #{r['job_id']}: {r.get('error', 'unknown')}")

    asyncio.run(run())


def cmd_stats():
    """Show pipeline statistics."""
    from database.db import init_db, get_stats
    init_db()

    stats = get_stats()
    print("\nDIOUBI CANNON -- Pipeline Stats")
    print("-" * 40)
    print(f"   Total jobs:      {stats['jobs_total']}")
    print(f"   New:             {stats['jobs_new']}")
    print(f"   Approved:        {stats['jobs_approved']}")
    print(f"   Skipped:         {stats['jobs_skipped']}")
    print(f"   Generated:       {stats['jobs_generated']}")
    print(f"   Sent:            {stats['jobs_sent']}")
    print(f"   Drafts ready:    {stats['drafts_ready']}")
    print(f"   Sent today:      {stats['sent_today']}")
    print("-" * 40)


COMMANDS = {
    "serve": cmd_serve,
    "harvest": cmd_harvest,
    "classify": cmd_classify,
    "generate": cmd_generate,
    "stats": cmd_stats,
}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        cmd_serve()  # Default: start the web server
    else:
        cmd_name = sys.argv[1].lower()
        if cmd_name in COMMANDS:
            COMMANDS[cmd_name]()
        elif cmd_name in ("-h", "--help", "help"):
            print(__doc__)
        else:
            print(f"Unknown command: {cmd_name}")
            print(__doc__)
            sys.exit(1)
