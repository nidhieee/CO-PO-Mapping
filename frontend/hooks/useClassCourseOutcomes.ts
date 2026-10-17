import { useEffect, useState } from "react";
import * as classesApi from "@/services/classes";
import * as coursePoliciesApi from "@/services/coursePolicies";
import type { CourseOutcomeOption } from "@/components/class-dashboard/CosTestedPicker";

/** The COs of a class's course policy (for "COs tested", T4.1). Loads only
 * while `enabled`; an empty list when the class has no policy yet. */
export function useClassCourseOutcomes(classId: string | null | undefined, enabled: boolean) {
  const [options, setOptions] = useState<CourseOutcomeOption[]>([]);
  const [loadedFor, setLoadedFor] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled || !classId || loadedFor === classId) return;
    let cancelled = false;
    classesApi
      .listCoursePoliciesForClass(classId)
      .then((policies) => (policies[0] ? coursePoliciesApi.getCoursePolicy(policies[0].id) : null))
      .then((policy) => {
        if (cancelled) return;
        setOptions((policy?.course_outcomes ?? []).map((co) => ({ id: co.id, code: co.code, description: co.description })));
        setLoadedFor(classId);
      })
      .catch(() => {
        // The picker shows "no course outcomes"; the backend still checks the choice
      });
    return () => {
      cancelled = true;
    };
  }, [classId, enabled, loadedFor]);

  return { options, loading: enabled && Boolean(classId) && loadedFor !== classId };
}
