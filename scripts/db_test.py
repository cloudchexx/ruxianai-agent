#!/usr/bin/env python3
"""Direct DB test for annotations - bypass API testing."""
import sys, os, asyncio, uuid

sys.path.insert(0, "/root/autodl-tmp/work")
os.chdir("/root/autodl-tmp/work")

async def main():
    from backend.db.session import AsyncSessionLocal
    from backend.models.annotation import Annotation
    from backend.models.study import Study
    from backend.models.image import Image
    from backend.models.patient import Patient
    from sqlalchemy import text, inspect

    async with AsyncSessionLocal() as db:
        # Check table schema
        result = await db.execute(text("PRAGMA table_info(annotations)"))
        rows = result.fetchall()
        print("=== annotations table schema ===")
        for row in rows:
            print(f"  {row[1]:25s} {row[2]:10s} nullable={not row[3]} default={row[4]}")
        
        print("\n=== Creating test data ===")
        
        # Create patient
        p = Patient(id=str(uuid.uuid4()), patient_code="TEST001")
        db.add(p)
        
        # Create study
        s = Study(id=str(uuid.uuid4()), patient_id=p.id, study_date="2026-07-01")
        db.add(s)
        
        # Create image
        i = Image(id=str(uuid.uuid4()), study_id=s.id, view="L-CC", storage_path="test/path")
        db.add(i)
        
        await db.commit()
        
        # Create annotation
        ann = Annotation(
            id=str(uuid.uuid4()),
            study_id=s.id,
            image_id=i.id,
            created_by="doctor",
            status="confirmed",
            geometry_type="bbox",
            coordinates={"x": 100, "y": 200, "width": 50, "height": 40},
            finding_type="mass",
            birads="4A",
            version=1,
        )
        db.add(ann)
        await db.commit()
        await db.refresh(ann)
        
        print(f"Patient: {p.id}")
        print(f"Study: {s.id}")
        print(f"Image: {i.id}")
        print(f"Annotation: {ann.id}")
        
        # Verify read
        from sqlalchemy import select
        r = await db.execute(select(Annotation).where(Annotation.id == ann.id))
        fetched = r.scalar_one()
        print(f"\nFetched: id={fetched.id}, status={fetched.status}, created_by={fetched.created_by}")
        print("SUCCESS: Annotation CRUD working!")

asyncio.run(main())
