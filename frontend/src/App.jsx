import {
    BrowserRouter,
    Routes,
    Route,
} from "react-router-dom";

import Login from "./pages/Login";
import FacultyDashboard from "./pages/FacultyDashboard";
import StudentAttendance from "./pages/StudentAttendance";
import StudentRegistration from "./pages/StudentRegistration";
import { InAppBrowserGate } from "./components/PhoneSetupHelp";
import { Toaster } from "react-hot-toast";

function App() {

    return (

        <BrowserRouter>

            {/* Shows toast messages (errors, success) on every page */}
            <Toaster position="top-center" />

            <Routes>

                {/* Login Page */}
                <Route
                    path="/"
                    element={<Login />}
                />

                {/* Faculty Dashboard */}
                <Route
                    path="/faculty"
                    element={<FacultyDashboard />}
                />

                {/* Student Attendance */}
                <Route
                    path="/attendance/:id"
                    element={<InAppBrowserGate><StudentAttendance /></InAppBrowserGate>}
                />

                {/* Student Registration */}
                <Route
                    path="/register"
                    element={<InAppBrowserGate><StudentRegistration /></InAppBrowserGate>}
                />

            </Routes>

        </BrowserRouter>

    );

}

export default App;