import "./globals.css";
import { ToastProvider } from "../context/ToastContext";
import { LocaleProvider } from "../context/LocaleContext";
import { SiteHeader } from "../components/SiteHeader";
import { SiteFooter } from "../components/SiteFooter";

export const metadata = {
  title: "Copilote PME",
  description: "Automatisations guidées pour petites entreprises exportatrices : préparer, tester, valider avant toute action.",
};
export const viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" dir="ltr">
      <body className="min-h-screen bg-paper text-ink antialiased">
        <LocaleProvider>
          <ToastProvider>
            <div className="flex min-h-screen flex-col">
              <SiteHeader />
              <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 pt-6 pb-24 focus:outline-none sm:px-6 sm:pt-10 lg:pb-10">
                {children}
              </main>
              <SiteFooter />
            </div>
          </ToastProvider>
        </LocaleProvider>
      </body>
    </html>
  );
}
