import { useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import clsx from "clsx";
import { auth } from "../lib/api";

export function Logo() {
  return (
    <Link
      to="/"
      className="inline-flex items-center gap-2"
      aria-label="TripMate Rehearsal home"
    >
      <img src="/icon.svg" alt="" className="size-7" />
      <span className="display whitespace-nowrap text-base font-semibold sm:text-lg">
        TripMate<span className="hidden min-[440px]:inline"> Rehearsal</span>
      </span>
    </Link>
  );
}

export function Shell() {
  const [who, setWho] = useState(auth());
  useEffect(() => {
    const on = () => setWho(auth());
    window.addEventListener("tripmate-auth", on);
    return () => window.removeEventListener("tripmate-auth", on);
  }, []);
  const link = ({ isActive }: { isActive: boolean }) =>
    clsx(
      "whitespace-nowrap rounded-md px-2 py-1.5 text-sm sm:px-2.5",
      isActive ? "text-ink" : "text-ink-2 hover:text-ink",
    );
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex items-center gap-3 px-4 py-3 print:hidden sm:gap-4 sm:px-8">
        <Logo />
        <nav
          className="ml-auto flex items-center gap-0.5 sm:gap-1"
          aria-label="Main"
        >
          <NavLink to="/how" className={link}>
            <span className="sm:hidden">How</span>
            <span className="hidden sm:inline">How it works</span>
          </NavLink>
          <NavLink to="/trips" className={link}>
            My trips
          </NavLink>
          <NavLink to="/account" className={link}>
            {who ? who.user.email : "Sign in"}
          </NavLink>
        </nav>
      </header>
      <main className="flex-1">
        <Outlet />
      </main>
    </div>
  );
}
