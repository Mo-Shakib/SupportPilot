import "@fontsource-variable/inter";
import "./globals.css";
import Shell from "@/components/Shell";

export const metadata = {
  title: "SupportPilot · Support workspace",
  description:
    "Manage support tickets, review drafts and track team performance.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
