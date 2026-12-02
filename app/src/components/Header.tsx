import { Link, useLocation } from "react-router-dom";
import PwaUpdate from "./PwaUpdate";

const STEPS = [
  { label: "Location", match: (p: string) => p === "/home" },
  {
    label: "Tour time",
    match: (p: string) => p === "/plan" || p.startsWith("/new-day"),
  },
  { label: "Categories", match: (p: string) => p === "/categories" },
];

function Stepper({ current }: { current: number }) {
  return (
    <nav className="px-4 pb-3">
      <ol className="flex items-center gap-2 text-xs font-medium">
        {STEPS.map((step, i) => {
          const done = i < current;
          const active = i === current;
          return (
            <li key={step.label} className="contents">
              {i > 0 && <span className="flex-1 h-px bg-gray-200" />}
              <span className="flex items-center gap-1.5">
                <span
                  className={`w-6 h-6 rounded-full flex items-center justify-center ${
                    done
                      ? "bg-orange-200 text-orange-700"
                      : active
                      ? "bg-orange-600 text-white"
                      : "bg-gray-200 text-gray-500"
                  }`}
                >
                  {done ? "✓" : i + 1}
                </span>
                <span className={active ? "text-gray-800" : "text-gray-400"}>
                  {step.label}
                </span>
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

export default function Header() {
    const { pathname } = useLocation();
    const currentStep = STEPS.findIndex((s) => s.match(pathname));

    return (
        <header className="relative z-[2000] flex-shrink-0 bg-white border-b border-gray-200 pt-[env(safe-area-inset-top)]">
            <div className="h-16 px-4 flex items-center justify-between gap-3">
                <Link to="/" className="flex items-center gap-2">
                    <img
                        src="/icon-192.png"
                        alt="TripPlanner logo"
                        width={36}
                        height={36}
                        className="w-9 h-9 rounded-xl object-contain"
                    />

                    <span className="text-xl font-bold tracking-tight text-gray-700">
                        Trip<span className="text-orange-600">Planner</span>
                    </span>
                </Link>

                <PwaUpdate />
            </div>

            {currentStep !== -1 && (
                <Stepper current={currentStep} />
            )}
        </header>
    );
}
