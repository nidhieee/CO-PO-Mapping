import { Navbar } from "@/components/dashboard/Navbar";
import { Footer } from "@/components/dashboard/Footer";
import dashboardData from "@/mock/dashboard.json";

export default function TeacherLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <>
      <Navbar teacher={dashboardData.teacher_profile} />
      <main className="flex-1">{children}</main>
      <Footer />
    </>
  );
}
