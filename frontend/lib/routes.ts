/**
 * The app's URLs are built from readable slugs, never from ids (UX-04):
 *   /dm                      a course
 *   /dm/btech-aids-a         a class
 *   /dm/btech-aids-a/mt-1    an assessment
 *   /dm/btech-aids-a/course-policy   the class's course policy review page
 * Build every link and router push with these helpers.
 */

export const DASHBOARD_PATH = "/dashboard";
export const LOGIN_PATH = "/login";
export const PROFILE_PATH = "/profile";
export const HELP_PATH = "/help";
export const ADMIN_PATH = "/admin";

export function coursePath(courseSlug: string): string {
  return `/${encodeURIComponent(courseSlug)}`;
}

export function classPath(courseSlug: string, classSlug: string): string {
  return `${coursePath(courseSlug)}/${encodeURIComponent(classSlug)}`;
}

export function assessmentPath(courseSlug: string, classSlug: string, assessmentSlug: string): string {
  return `${classPath(courseSlug, classSlug)}/${encodeURIComponent(assessmentSlug)}`;
}

/** The course policy review page (T2.2). "course-policy" is a reserved
 * assessment slug in the backend, so no assessment can take this URL. */
export function coursePolicyReviewPath(courseSlug: string, classSlug: string): string {
  return `${classPath(courseSlug, classSlug)}/course-policy`;
}

/** The deepest path the given slugs describe. */
export function recordPath(courseSlug: string, classSlug?: string, assessmentSlug?: string): string {
  if (classSlug && assessmentSlug) return assessmentPath(courseSlug, classSlug, assessmentSlug);
  if (classSlug) return classPath(courseSlug, classSlug);
  return coursePath(courseSlug);
}

/** Opens the Add Class wizard at step 2 for a draft class, on its course page. */
export function resumeDraftPath(courseSlug: string, classSlug: string): string {
  return `${coursePath(courseSlug)}?resumeDraft=${encodeURIComponent(classSlug)}`;
}
