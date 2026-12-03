from sqlalchemy import text
from app.database import engine

def run_database_migrations():
    """
    Safely adds any missing columns to existing SQLite database tables
    without dropping or modifying existing records.
    Also migrates 'image_analyses.section_id' to nullable so that
    analyses can be stored without a mandatory section association,
    and adds 'user_id' and 'analysis_mode' to 'image_analyses'.
    """
    with engine.connect() as conn:
        # 1. Check columns in 'estates'
        cursor = conn.execute(text("PRAGMA table_info(estates)"))
        existing_estate_cols = [row[1] for row in cursor.fetchall()]

        estate_cols_to_add = [
            ("user_id", "INTEGER"),
            ("coffee_variety", "VARCHAR(100) DEFAULT 'Arabica (Selection 795)'"),
            ("total_workers", "INTEGER DEFAULT 0"),
            ("total_hectares", "FLOAT"),
            ("area_unit", "VARCHAR(20) DEFAULT 'acres'"),
            ("description", "TEXT"),
            ("boundary_geojson", "TEXT"),
        ]
        for col_name, col_type in estate_cols_to_add:
            if col_name not in existing_estate_cols:
                try:
                    conn.execute(text(f"ALTER TABLE estates ADD COLUMN {col_name} {col_type}"))
                    print(f"[Migration] Added column '{col_name}' to 'estates'")
                except Exception as e:
                    print(f"[Migration] Notice on estates.{col_name}: {e}")

        # 2. Check columns in 'sections' & make area_acres nullable if currently NOT NULL
        cursor = conn.execute(text("PRAGMA table_info(sections)"))
        section_info = {row[1]: row for row in cursor.fetchall()}
        existing_section_cols = list(section_info.keys())

        section_cols_to_add = [
            ("area_hectares", "FLOAT"),
            ("color", "VARCHAR(20) DEFAULT '#15803d'"),
            ("boundary_geojson", "TEXT"),
        ]
        for col_name, col_type in section_cols_to_add:
            if col_name not in existing_section_cols:
                try:
                    conn.execute(text(f"ALTER TABLE sections ADD COLUMN {col_name} {col_type}"))
                    print(f"[Migration] Added column '{col_name}' to 'sections'")
                except Exception as e:
                    print(f"[Migration] Notice on sections.{col_name}: {e}")

        if "area_acres" in section_info and section_info["area_acres"][3] == 1:
            try:
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                conn.execute(text("""
                    CREATE TABLE sections_new (
                        id INTEGER NOT NULL PRIMARY KEY,
                        estate_id INTEGER NOT NULL,
                        name VARCHAR(100) NOT NULL,
                        section_code VARCHAR(20) NOT NULL,
                        area_acres FLOAT,
                        area_hectares FLOAT,
                        color VARCHAR(20) DEFAULT '#15803d',
                        boundary_geojson TEXT,
                        coffee_variety VARCHAR(100),
                        elevation_meters FLOAT,
                        slope_aspect VARCHAR(50),
                        soil_type VARCHAR(100),
                        planting_year INTEGER,
                        shade_tree_species VARCHAR(150),
                        target_plants_per_acre INTEGER,
                        available_workers INTEGER,
                        min_workers_needed INTEGER,
                        max_workers_allowed INTEGER,
                        status VARCHAR(50),
                        notes TEXT,
                        is_sample_data BOOLEAN,
                        created_at DATETIME,
                        updated_at DATETIME,
                        FOREIGN KEY (estate_id) REFERENCES estates (id) ON DELETE CASCADE
                    )
                """))
                conn.execute(text("INSERT INTO sections_new SELECT id, estate_id, name, section_code, area_acres, area_hectares, color, boundary_geojson, coffee_variety, elevation_meters, slope_aspect, soil_type, planting_year, shade_tree_species, target_plants_per_acre, available_workers, min_workers_needed, max_workers_allowed, status, notes, is_sample_data, created_at, updated_at FROM sections"))
                conn.execute(text("DROP TABLE sections"))
                conn.execute(text("ALTER TABLE sections_new RENAME TO sections"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_sections_id ON sections (id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_sections_estate_id ON sections (estate_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_sections_section_code ON sections (section_code)"))
                conn.execute(text("PRAGMA foreign_keys=ON"))
                print("[Migration] Migrated 'sections.area_acres' to nullable")
            except Exception as e:
                print(f"[Migration] Notice on sections rebuild: {e}")

        # 3. Migrate 'image_analyses.section_id' to nullable if it is currently NOT NULL.
        cursor = conn.execute(text("PRAGMA table_info(image_analyses)"))
        analysis_info = {row[1]: row for row in cursor.fetchall()}
        if "section_id" in analysis_info and analysis_info["section_id"][3] == 1:
            try:
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                conn.execute(text("""
                    CREATE TABLE image_analyses_new (
                        id INTEGER NOT NULL PRIMARY KEY,
                        user_id INTEGER,
                        section_id INTEGER,
                        original_filename VARCHAR(255) NOT NULL,
                        storage_path VARCHAR(500) NOT NULL,
                        annotated_storage_path VARCHAR(500),
                        uploaded_at DATETIME,
                        analyzed_at DATETIME,
                        analysis_mode VARCHAR(50) DEFAULT 'branch',
                        model_version VARCHAR(100),
                        model_status_at_inference VARCHAR(100),
                        inference_time_ms FLOAT,
                        confidence_threshold FLOAT,
                        total_cherries INTEGER,
                        dark_brown_count INTEGER,
                        green_count INTEGER,
                        low_visibility_count INTEGER,
                        red_count INTEGER,
                        yellow_count INTEGER,
                        dark_brown_pct FLOAT,
                        green_pct FLOAT,
                        low_visibility_pct FLOAT,
                        red_pct FLOAT,
                        yellow_pct FLOAT,
                        maturity_stage VARCHAR(50),
                        maturity_notes TEXT,
                        detections_json TEXT,
                        is_sample_data BOOLEAN,
                        FOREIGN KEY (section_id) REFERENCES sections (id) ON DELETE CASCADE,
                        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                    )
                """))
                conn.execute(text("INSERT INTO image_analyses_new SELECT id, NULL, section_id, original_filename, storage_path, annotated_storage_path, uploaded_at, analyzed_at, 'branch', model_version, model_status_at_inference, inference_time_ms, confidence_threshold, total_cherries, dark_brown_count, green_count, low_visibility_count, red_count, yellow_count, dark_brown_pct, green_pct, low_visibility_pct, red_pct, yellow_pct, maturity_stage, maturity_notes, detections_json, is_sample_data FROM image_analyses"))
                conn.execute(text("DROP TABLE image_analyses"))
                conn.execute(text("ALTER TABLE image_analyses_new RENAME TO image_analyses"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_image_analyses_id ON image_analyses (id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_image_analyses_user_id ON image_analyses (user_id)"))
                conn.execute(text("PRAGMA foreign_keys=ON"))
                print("[Migration] Migrated 'image_analyses.section_id' to nullable and added 'user_id'")
            except Exception as e:
                print(f"[Migration] Notice on image_analyses rebuild: {e}")
        else:
            # Check if user_id column exists in image_analyses
            if "user_id" not in analysis_info:
                try:
                    conn.execute(text("ALTER TABLE image_analyses ADD COLUMN user_id INTEGER REFERENCES users (id) ON DELETE CASCADE"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_image_analyses_user_id ON image_analyses (user_id)"))
                    print("[Migration] Added 'user_id' column to 'image_analyses'")
                except Exception as e:
                    print(f"[Migration] Notice on adding user_id: {e}")

        # 4. Check for new columns in 'image_analyses'
        cursor = conn.execute(text("PRAGMA table_info(image_analyses)"))
        current_analysis_cols = [row[1] for row in cursor.fetchall()]
        analysis_cols_to_add = [
            ("analysis_mode", "VARCHAR(50) DEFAULT 'branch'"),
            ("estate_id", "INTEGER"),
            ("session_id", "VARCHAR(64)"),
            ("plant_ripeness_score", "INTEGER DEFAULT 0"),
            ("evaluable_cherries", "INTEGER DEFAULT 0"),
            ("tiles_processed", "INTEGER DEFAULT 1"),
        ]
        for col_name, col_type in analysis_cols_to_add:
            if col_name not in current_analysis_cols:
                try:
                    conn.execute(text(f"ALTER TABLE image_analyses ADD COLUMN {col_name} {col_type}"))
                    print(f"[Migration] Added column '{col_name}' to 'image_analyses'")
                except Exception as e:
                    print(f"[Migration] Notice on image_analyses.{col_name}: {e}")
        # 5. Ensure 'workers' & 'labour_allocations' have all required columns (for legacy DBs)
        cursor = conn.execute(text("PRAGMA table_info(workers)"))
        worker_cols = [row[1] for row in cursor.fetchall()]
        if worker_cols:
            for col_name, col_type in [
                ("user_id", "INTEGER"),
                ("estate_id", "INTEGER"),
                ("worker_code", "VARCHAR(30) DEFAULT 'W-001'"),
                ("name", "VARCHAR(100) DEFAULT 'Worker'"),
                ("phone", "VARCHAR(30) DEFAULT ''"),
                ("employment_status", "VARCHAR(30) DEFAULT 'active'"),
                ("current_section_id", "INTEGER"),
                ("created_at", "DATETIME"),
                ("updated_at", "DATETIME"),
            ]:
                if col_name not in worker_cols:
                    try:
                        conn.execute(text(f"ALTER TABLE workers ADD COLUMN {col_name} {col_type}"))
                        print(f"[Migration] Added column '{col_name}' to 'workers'")
                    except Exception as e:
                        print(f"[Migration] Notice on workers.{col_name}: {e}")

        cursor = conn.execute(text("PRAGMA table_info(labour_allocations)"))
        labour_cols = [row[1] for row in cursor.fetchall()]
        if labour_cols:
            for col_name, col_type in [
                ("user_id", "INTEGER"),
                ("estate_id", "INTEGER"),
                ("created_at", "DATETIME"),
                ("confirmed_at", "DATETIME"),
                ("status", "VARCHAR(30) DEFAULT 'recommended'"),
                ("total_available_workers", "INTEGER DEFAULT 0"),
                ("total_allocated_workers", "INTEGER DEFAULT 0"),
                ("freshness_days_limit", "INTEGER DEFAULT 3"),
                ("override_used", "BOOLEAN DEFAULT 0"),
                ("override_reason", "TEXT"),
                ("allocations_json", "TEXT DEFAULT '[]'"),
            ]:
                if col_name not in labour_cols:
                    try:
                        conn.execute(text(f"ALTER TABLE labour_allocations ADD COLUMN {col_name} {col_type}"))
                        print(f"[Migration] Added column '{col_name}' to 'labour_allocations'")
                    except Exception as e:
                        print(f"[Migration] Notice on labour_allocations.{col_name}: {e}")

        cursor = conn.execute(text("PRAGMA table_info(harvest_operations)"))
        harvest_op_cols = [row[1] for row in cursor.fetchall()]
        if harvest_op_cols and "cycle_number" not in harvest_op_cols:
            try:
                conn.execute(text("ALTER TABLE harvest_operations ADD COLUMN cycle_number INTEGER NOT NULL DEFAULT 1"))
                print("[Migration] Added column 'cycle_number' to 'harvest_operations'")
            except Exception as e:
                print(f"[Migration] Notice on harvest_operations.cycle_number: {e}")

        cursor = conn.execute(text("PRAGMA table_info(app_settings)"))
        settings_cols = [row[1] for row in cursor.fetchall()]
        if settings_cols and "harvest_ready_threshold_pct" not in settings_cols:
            try:
                conn.execute(text("ALTER TABLE app_settings ADD COLUMN harvest_ready_threshold_pct FLOAT DEFAULT 65.0"))
                print("[Migration] Added column 'harvest_ready_threshold_pct' to 'app_settings'")
            except Exception as e:
                print(f"[Migration] Notice on app_settings.harvest_ready_threshold_pct: {e}")

        conn.commit()
