import { Navbar } from "@/components/dashboard/Navbar";
import { Footer } from "@/components/dashboard/Footer";
import { LayoutContainer } from "@/components/shared/LayoutContainer";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { DataProvider } from "@/components/providers/DataProvider";

export default function TeacherLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // AuthProvider is the route guard: nothing below it renders (and no data
  // is loaded) until someone is signed in.
  return (
    <AuthProvider>
      <DataProvider>
        <Navbar />
        <main className="flex-1 min-h-[calc(100vh-64px)] bg-[#F3F4F6] font-body">
          <LayoutContainer className="pt-3 pb-6 sm:pt-4 sm:pb-8 lg:pt-5 lg:pb-10">
            {children}
          </LayoutContainer>
        </main>
        <Footer />
      </DataProvider>
    </AuthProvider>
  );
}
