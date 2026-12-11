import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import clsx from "clsx";
import { auth } from "../lib/api";

export function Logo() {
  return (
    <Link
      to="/"
      className="group inline-flex items-center gap-2 rounded-lg"
      aria-label="TripMate Rehearsal home"
    >
      <img
        src="/icon.svg"
        alt=""
        className="size-7 transition-transform duration-300 ease-[var(--ease-spring)] group-hover:-rotate-6 group-hover:scale-110"
      />
      <span className="display whitespace-nowrap text-base font-semibold sm:text-lg">
        TripMate<span className="hidden min-[440px]:inline"> Rehearsal</span>
      </span>
    </Link>
  );
}

export function Shell() {
  const [who, setWho] = useState(auth());
  const { pathname, hash } = useLocation();
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 8);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  // A new page starts at the top, unless the link points at a section of it.
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
    else window.scrollTo(0, 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);
  useEffect(() => {
    const on = () => setWho(auth());
    window.addEventListener("tripmate-auth", on);
    return () => window.removeEventListener("tripmate-auth", on);
  }, []);
  const link = ({ isActive }: { isActive: boolean }) =>
    clsx(
      "max-w-[11rem] truncate whitespace-nowrap rounded-full px-2.5 py-1.5 text-sm font-medium transition-[background-color,color,box-shadow] duration-200 sm:px-3.5",
      isActive
        ? "bg-card text-ink shadow-[var(--shadow-soft)]"
        : "text-ink-2 hover:bg-card/70 hover:text-ink",
    );
  return (
    <div className="flex min-h-dvh flex-col">
      <header
        className={clsx(
          "sticky top-0 z-30 flex items-center gap-3 px-4 py-3 transition-[background-color,box-shadow,backdrop-filter] duration-300 print:hidden sm:gap-4 sm:px-8",
          scrolled
            ? "bg-paper/80 shadow-[0_1px_0_rgb(211_224_229/0.9),0_10px_30px_-24px_rgb(26_34_56/0.5)] backdrop-blur-md"
            : "bg-transparent",
        )}
      >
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
          <NavLink to="/account" className={link} title={who?.user.email}>
            {who ? (
              <>
                <span className="sm:hidden">Account</span>
                <span className="hidden sm:inline">{who.user.email}</span>
              </>
            ) : (
              "Sign in"
            )}
          </NavLink>
        </nav>
      </header>
      <main key={pathname} className="page-in flex-1">
        <Outlet />
      </main>
    </div>
  );
}
