-- Run for an existing deployment. The fresh profile schema contains the same table.
USE seclab_profile;

CREATE TABLE IF NOT EXISTS video_observation_session (
  teaching_class_id BIGINT NOT NULL,
  course_id INT NOT NULL,
  student_id BIGINT NOT NULL,
  session_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  facing_samples INT UNSIGNED NOT NULL DEFAULT 0,
  turned_samples INT UNSIGNED NOT NULL DEFAULT 0,
  unknown_samples INT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (teaching_class_id, course_id, student_id, session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
