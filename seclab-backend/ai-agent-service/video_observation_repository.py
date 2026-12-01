from database import get_connection
from teacher_repository import require_owned_teaching_class


def list_video_observation_classes(student_id: int, course_id: int) -> list[dict]:
    with get_connection() as conn, conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT tc.teaching_class_id AS teachingClassId, tc.class_name AS className,
                   tc.academic_year AS academicYear, tc.semester
            FROM userservice.teaching_class_student tcs
            JOIN userservice.teaching_class tc USING (teaching_class_id)
            JOIN userservice.teaching_class_course tcc USING (teaching_class_id)
            WHERE tcs.student_id = %s AND tcc.course_id = %s AND tc.status = 'ACTIVE'
            ORDER BY tc.academic_year DESC, tc.semester DESC, tc.class_name, tc.teaching_class_id
            """,
            (student_id, course_id),
        )
        return list(cursor.fetchall())


def save_video_observation(
    student_id: int, class_id: int, course_id: int, session_id: str,
    facing: int, turned: int, unknown: int,
) -> None:
    with get_connection() as conn, conn.cursor() as cursor:
        # Keep membership and course assignment stable until the write commits.
        cursor.execute(
            """
            SELECT tc.teaching_class_id
            FROM userservice.teaching_class tc
            JOIN userservice.teaching_class_student tcs USING (teaching_class_id)
            JOIN userservice.teaching_class_course tcc USING (teaching_class_id)
            WHERE tc.teaching_class_id = %s AND tcs.student_id = %s
              AND tcc.course_id = %s AND tc.status = 'ACTIVE'
            FOR SHARE
            """,
            (class_id, student_id, course_id),
        )
        if cursor.fetchone() is None:
            raise PermissionError("当前账号无法向该教学班提交这门课程的观察统计。")

        # A delayed or repeated cumulative snapshot cannot roll back counts.
        cursor.execute(
            """
            INSERT INTO video_observation_session
                (teaching_class_id, course_id, student_id, session_id,
                 facing_samples, turned_samples, unknown_samples)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                facing_samples = GREATEST(facing_samples, %s),
                turned_samples = GREATEST(turned_samples, %s),
                unknown_samples = GREATEST(unknown_samples, %s)
            """,
            (class_id, course_id, student_id, session_id, facing, turned, unknown,
             facing, turned, unknown),
        )
        conn.commit()


def get_video_observation_summary(teacher_id: int, class_id: int, course_id: int) -> dict:
    require_owned_teaching_class(teacher_id, class_id)
    with get_connection() as conn, conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(DISTINCT obs.student_id) AS participantCount,
                   COALESCE(SUM(obs.facing_samples), 0) AS facing,
                   COALESCE(SUM(obs.turned_samples), 0) AS turned,
                   COALESCE(SUM(obs.unknown_samples), 0) AS unknown
            FROM userservice.teaching_class_course tcc
            JOIN userservice.teaching_class tc USING (teaching_class_id)
            LEFT JOIN video_observation_session obs ON obs.teaching_class_id = tcc.teaching_class_id
                AND obs.course_id = tcc.course_id AND EXISTS (
                    SELECT 1 FROM userservice.teaching_class_student tcs
                    JOIN userservice.user u ON u.user_id = tcs.student_id
                    WHERE tcs.teaching_class_id = obs.teaching_class_id AND tcs.student_id = obs.student_id
                      AND COALESCE(u.is_deleted, 0) = 0
                )
            WHERE tc.teacher_id = %s AND tcc.teaching_class_id = %s AND tcc.course_id = %s
            GROUP BY tcc.teaching_class_id, tcc.course_id
            """,
            (teacher_id, class_id, course_id),
        )
        row = cursor.fetchone()
    if row is None:
        raise KeyError("该教学班未配置这门课程。")
    return {key: int(value) for key, value in row.items()}
