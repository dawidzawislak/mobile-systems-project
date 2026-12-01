import { BrowserRouter as Router, Routes, Route } from "react-router-dom";
import Home from "./pages/Home";
import Plan from "./pages/Plan";
import NewDay from "./pages/NewDay";
import Schedule from "./pages/Schedule";
import ChooseCategories from "./pages/ChooseCategories";
import Map from "./pages/Map";
import HomePage from "./pages/HomePage";
import Header from "./components/Header";
import PwaUpdate from "./components/PwaUpdate";

export default function App() {
  return (
    <Router>
      <div className="h-[100dvh] w-full max-w-lg mx-auto flex flex-col bg-white sm:shadow-xl">
        <Header />
        <main className="flex-grow overflow-hidden">
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/home" element={<Home />} />
            <Route path="/plan" element={<Plan />} />
            <Route path="/new-day/:id" element={<NewDay />} />
            <Route path="/categories" element={<ChooseCategories />} />
            <Route path="/schedule" element={<Schedule />} />
            <Route path="/map" element={<Map />} />
            <Route path="/details/:id" element={<></>} />
          </Routes>
        </main>

        <PwaUpdate />
      </div>
    </Router>
  );
}
