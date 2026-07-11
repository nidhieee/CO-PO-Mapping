import { Navbar } from "@/components/dashboard/Navbar";
import { Footer } from "@/components/dashboard/Footer";
import { LayoutContainer } from "@/components/shared/LayoutContainer";
import { DataProvider } from "@/components/providers/DataProvider";

export default function TeacherLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <DataProvider>
      <Navbar />
      <main className="flex-1 min-h-[calc(100vh-64px)] bg-[#F3F4F6] font-body">
        <LayoutContainer className="py-6 sm:py-8 lg:py-10">
          {children}
        </LayoutContainer>
      </main>
      <Footer />
    </DataProvider>
  );
}
