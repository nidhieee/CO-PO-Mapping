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
        <div className="min-h-screen flex flex-col">
          <Navbar />
          <main className="flex-1 bg-page font-body flex flex-col">
            <LayoutContainer className="pt-3 pb-6 sm:pt-4 sm:pb-8 lg:pt-5 lg:pb-10 flex-1 flex flex-col">
              {children}
            </LayoutContainer>
          </main>
          <Footer />
        </div>
      </DataProvider>
    </AuthProvider>
  );
}
