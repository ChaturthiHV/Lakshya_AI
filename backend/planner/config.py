"""Planner weights and limits.

Every number here is a NAMED ASSUMPTION chosen by the team, not a measured fact. The report must say so,
and evaluation/ (feature 96) varies them in simulation. Change them here, nowhere else.
"""

# Priority score (feature 21): score = sum(weight * component), each component is in 0..1.
W_EXAM_URGENCY = 0.35  # how close the next exam / internal is
W_WEAKNESS = 0.20  # low scores or high self-rated difficulty
W_CREDITS = 0.10  # credit weight of the subject
W_GAP = 0.25  # size of the skill gap (career tasks)
W_BACKLOG = 0.10  # work that was missed and carried over

EXAM_URGENCY_HORIZON_DAYS = 28  # an exam further away than this adds no urgency
MAX_CREDITS = 4  # used only to scale the credit component
MAX_LEVEL = 4

# Scheduling
SESSION_MIN_MINUTES = 30  # shortest block worth scheduling
SESSION_MAX_MINUTES = 90  # longest single block
DAY_SLOT_MINUTES = 15  # all durations are multiples of this
SECOND_BLOCK_PENALTY = 0.5  # a subject already on today's plan counts half for a second block

# Share of weekly hours for academics vs career when both have work
ACADEMIC_SHARE_DEFAULT = 0.60
ACADEMIC_SHARE_EXAM_WINDOW = 0.85  # when any exam is inside EXAM_WINDOW_DAYS
EXAM_WINDOW_DAYS = 14

# Career work per week
MAX_CAREER_SKILLS_PER_WEEK = 3  # focus: a few skills at a time rather than a thin slice of many
CAREER_SKILL_MAX_WEEK_MINUTES = 240  # per skill per week

# Exam-aware shifting (feature 28)
EXAM_SHIFT_DAYS = 3  # the last N days before an exam are reserved for that subject
EXAM_SHIFT_SUBJECT_SHARE = 0.70  # share of those days' minutes given to the exam subject

# Buffer time (feature 24)
BUFFER_FRACTION = 0.15  # of each day's minutes kept free
BUFFER_MIN_DAY_MINUTES = 60  # days shorter than this get no buffer block

# Minimum plan mode (feature 23)
MIN_PLAN_FRACTION = 0.50  # share of the normal minutes kept
MIN_PLAN_KEEP_CAREER_ABOVE = 0.60  # career tasks stay only when their priority is at least this

# Risk (feature 50)
RISK_COMPLETION_AT_RISK = 0.60  # completion rate below this -> At Risk
RISK_COMPLETION_CRITICAL = 0.35
RISK_MISSED_STREAK_AT_RISK = 2  # consecutive days with something missed
RISK_MISSED_STREAK_CRITICAL = 4
RISK_EXAM_DAYS = 14  # "exam is close"
RISK_EXAM_LOW_PREP = 0.50  # prepared fraction below this near an exam -> At Risk
RISK_MIN_PLANNED_TASKS = 3  # below this the completion rate is too noisy to judge

# Attendance
ATTENDANCE_THRESHOLD = 75.0  # VTU's usual 75% rule; data/vtu/attendance_rule.md records the source

# Prerequisite blocking (feature 10): a prerequisite counts as learned at this level or higher
PREREQ_MIN_LEVEL = 2
# A skill at or above this level counts as covered in a role gap
ROLE_GAP_COVERED_LEVEL = 2

# Backlog (feature 22)
BACKLOG_MAX_CARRY = 3  # after this many reschedules a task is flagged instead of moved again
