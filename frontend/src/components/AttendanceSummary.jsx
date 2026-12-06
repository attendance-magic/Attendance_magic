import { useState } from "react";
import { FiBarChart2, FiCalendar, FiUsers, FiClock } from "react-icons/fi";

const toLocalDateKey = (value) => {
    const d = new Date(value);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

function getDateLabel(dateKey) {
    const todayKey = toLocalDateKey(new Date());
    const yesterday = new Date();
    yesterday.setDate(yesterday.getDate() - 1);
    const yesterdayKey = toLocalDateKey(yesterday);

    const [y, m, d] = dateKey.split("-");
    const formattedDate = `${d}-${m}-${y}`;

    if (dateKey === todayKey) {
        return <span className="flex items-center"><FiCalendar className="mr-2 text-blue-500" /> Today ({formattedDate})</span>;
    }
    if (dateKey === yesterdayKey) {
        return <span className="flex items-center"><FiCalendar className="mr-2 text-gray-500" /> Yesterday ({formattedDate})</span>;
    }
    return <span className="flex items-center"><FiCalendar className="mr-2 text-gray-500" /> {formattedDate}</span>;
}

const formatTime = (value) =>
    new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function AttendanceSummary({ sessions, selectedSessionId, fetchStudents }) {
    const [showHistory, setShowHistory] = useState(false);

    const todayKey = toLocalDateKey(new Date());

    // Group sessions by the day they were started
    const grouped = {};
    sessions.forEach((session) => {
        const key = toLocalDateKey(session.started_at);
        if (!grouped[key]) grouped[key] = [];
        grouped[key].push(session);
    });

    const displayDates = Object.keys(grouped)
        .filter((key) => showHistory || key === todayKey)
        .sort((a, b) => (a < b ? 1 : -1));

    return (
        <div className="mt-8">
            <div className="flex items-center justify-between mb-6">
                <div className="flex items-center gap-3">
                    <FiBarChart2 className="text-blue-600 w-8 h-8" />
                    <h2 className="text-2xl font-bold text-gray-900">
                        Attendance Summary
                    </h2>
                </div>
                <button
                    onClick={() => setShowHistory(!showHistory)}
                    className="flex items-center gap-2 bg-gray-100 hover:bg-gray-200 text-gray-700 px-4 py-2 rounded-lg font-medium transition-colors"
                >
                    <FiClock className="w-4 h-4" />
                    {showHistory ? "Hide History" : "View History"}
                </button>
            </div>

            {displayDates.length > 0 ? (
                displayDates.map((dateKey) => {
                    // Number sessions within the day in the order they were started
                    const daySessions = [...grouped[dateKey]].sort(
                        (a, b) => new Date(a.started_at) - new Date(b.started_at)
                    );

                    return (
                        <div key={dateKey} className="mb-8">
                            <h2 className="text-xl font-bold text-gray-700 mb-4 flex items-center">
                                {getDateLabel(dateKey)}
                            </h2>

                            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
                                {daySessions
                                    .map((session, i) => ({ session, number: i + 1 }))
                                    .reverse()
                                    .map(({ session, number }) => {
                                        const selected = session.session_id === selectedSessionId;
                                        return (
                                            <div
                                                key={session.session_id}
                                                className={`bg-white border rounded-3xl shadow-[0_4px_20px_rgb(0,0,0,0.08)] p-6 ${selected ? "border-blue-500 ring-2 ring-blue-200" : "border-gray-100"}`}
                                            >
                                                <div className="flex items-start justify-between gap-2">
                                                    <h3 className="text-xl font-bold text-gray-900">
                                                        Session {number}
                                                    </h3>
                                                    {session.is_active && (
                                                        <span className="text-xs font-bold bg-green-100 text-green-700 px-2 py-1 rounded-full">
                                                            LIVE
                                                        </span>
                                                    )}
                                                </div>

                                                <p className="text-gray-500 mt-1 font-medium flex items-center gap-1">
                                                    <FiClock className="w-4 h-4" />
                                                    {formatTime(session.started_at)} – {formatTime(session.expires_at)}
                                                </p>

                                                {session.sections.length > 0 && (
                                                    <p className="text-gray-600 mt-2 text-sm">
                                                        {session.sections
                                                            .map((s) => `${s.department}-${s.section} (${s.count})`)
                                                            .join(", ")}
                                                    </p>
                                                )}

                                                <p className="text-gray-500 mt-3 font-medium">
                                                    Students Present
                                                </p>

                                                <h1 className="text-5xl font-extrabold mt-2 text-blue-600 w-max">
                                                    {session.student_count}
                                                </h1>

                                                <button
                                                    onClick={() => fetchStudents(session, number, true)}
                                                    className="mt-6 w-full bg-blue-50 hover:bg-blue-100 text-blue-700 transition-all py-3 rounded-xl font-bold flex items-center justify-center gap-2"
                                                >
                                                    <FiUsers className="w-5 h-5" /> View Students
                                                </button>
                                            </div>
                                        );
                                    })}
                            </div>
                        </div>
                    );
                })
            ) : (
                <div className="py-8 text-center text-gray-500 font-medium">
                    No attendance sessions found for today.
                </div>
            )}
        </div>
    );
}

export default AttendanceSummary;
