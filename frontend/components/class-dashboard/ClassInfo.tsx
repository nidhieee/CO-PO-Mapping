import { Card } from "@/components/shared/Card";

interface ClassInfoProps {
  courseName?: string;
  division: string;
  semester: string;
  academicYear: string;
  totalStudents: number;
}

export function ClassInfo({
  courseName = "Course Name",
  division,
  semester,
  academicYear,
  totalStudents,
}: ClassInfoProps) {
  return (
    <Card className="p-6 bg-gradient-to-br from-[#242424] via-[#333333] to-[#464646] border-none shadow-lg rounded-xl h-full font-body">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-6">
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Course Name</p>
          <p className="font-semibold text-white">{courseName}</p>
        </div>
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Division</p>
          <p className="font-semibold text-white">{division}</p>
        </div>
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Semester</p>
          <p className="font-semibold text-white">{semester}</p>
        </div>
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Academic Year</p>
          <p className="font-semibold text-white">{academicYear}</p>
        </div>
        <div className="flex flex-col items-center justify-center text-center">
          <p className="text-sm text-gray-300 mb-1">Total Students</p>
          <p className="font-semibold text-white">{totalStudents}</p>
        </div>
      </div>
    </Card>
  );
}
