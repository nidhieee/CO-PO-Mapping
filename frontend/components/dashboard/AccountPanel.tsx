import { Modal } from "@/components/shared/Modal";
import { Button } from "@/components/shared/Button";
import { Input } from "@/components/shared/Input";
import { Avatar } from "@/components/shared/Avatar";
import { ModalCloseButton } from "@/components/shared/ModalCloseButton";
import { useData } from "@/components/providers/DataProvider";
import { AlertTriangle, Camera, Trash2, Info, LogOut } from "lucide-react";
import { useState, useRef } from "react";
import { cn } from "@/lib/utils";

export type AccountPanelTab = "profile" | "appearance" | "about" | "help";

interface AccountPanelProps {
  isOpen: boolean;
  onClose: () => void;
}

export function AccountPanel({ isOpen, onClose }: AccountPanelProps) {
  const { teacherProfile: teacherInfo, updateTeacherProfile } = useData();
  const [activeTab, setActiveTab] = useState<AccountPanelTab>("profile");
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handlePhotoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      const url = URL.createObjectURL(file);
      setPhotoPreview(url);
    }
  };

  const handleRemovePhoto = () => {
    setPhotoPreview(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleMockSave = async () => {
    setSubmitting(true);
    await new Promise((r) => setTimeout(r, 600));
    
    // Read the values directly from the DOM using IDs for the mock save
    const nameInput = document.getElementById('name') as HTMLInputElement;
    const designationInput = document.getElementById('designation') as HTMLInputElement;
    const departmentInput = document.getElementById('department') as HTMLInputElement;
    const emailInput = document.getElementById('email') as HTMLInputElement;
    
    updateTeacherProfile({
      name: nameInput?.value || teacherInfo.name,
      designation: designationInput?.value || teacherInfo.designation,
      department: departmentInput?.value || teacherInfo.department,
      email: emailInput?.value || teacherInfo.email,
      avatar: photoPreview
    });
    
    setSubmitting(false);
  };

  const handleLogout = async () => {
    setSubmitting(true);
    await new Promise((r) => setTimeout(r, 600));
    setSubmitting(false);
    setShowLogoutConfirm(false);
    onClose();
  };

  const renderContent = () => {
    switch (activeTab) {
      case "profile":
        return (
          <div className="space-y-4 animate-fade-in">
            <div>
              <h3 className="text-xl font-bold text-gray-900 mb-1">Profile</h3>
              <p className="text-sm text-gray-500">Manage your public information and account details.</p>
            </div>
            
            <div className="flex flex-col items-start gap-4">
              <div className="flex items-center justify-between w-full pb-5 border-b border-gray-100">
                <Avatar name={teacherInfo.name} size="lg" src={photoPreview} className="bg-primary text-white" />
                <div className="flex flex-col gap-2">
                  <input 
                    type="file" 
                    accept="image/jpeg,image/png,image/webp" 
                    className="hidden" 
                    ref={fileInputRef}
                    onChange={handlePhotoUpload}
                  />
                  <div className="flex flex-row gap-3 justify-end">
                    <Button variant="outline" size="sm" className="font-medium" onClick={() => fileInputRef.current?.click()}>
                      <Camera className="w-4 h-4 mr-2" /> Upload Photo
                    </Button>
                    <Button variant="outline" size="sm" className="font-medium text-primary hover:text-primary hover:bg-primary/10 border-primary/20" onClick={handleRemovePhoto}>
                      <Trash2 className="w-4 h-4 mr-2" /> Remove
                    </Button>
                  </div>
                </div>
              </div>

              <div className="flex-1 space-y-4 w-full">
                <Input label="Faculty Name" id="name" defaultValue={teacherInfo.name} />
                <Input label="Faculty ID" id="fac-id" defaultValue={teacherInfo.id} disabled className="bg-gray-50 text-gray-500" />
                <Input label="Designation" id="designation" defaultValue={teacherInfo.designation || "Assistant Professor"} />
                <Input label="Department" id="department" defaultValue={teacherInfo.department || "Computer Engineering"} />
                <Input label="Email Address" id="email" type="email" defaultValue={teacherInfo.email || "faculty@university.edu"} />
                
                <div className="pt-4 flex justify-end">
                  <Button variant="primary" onClick={handleMockSave} disabled={submitting}>
                    {submitting ? "Saving..." : "Save Changes"}
                  </Button>
                </div>
              </div>
            </div>
          </div>
        );
      
      case "appearance":
        return (
          <div className="space-y-8 animate-fade-in">
            <div>
              <h3 className="text-xl font-bold text-gray-900 mb-1">Appearance & Alerts</h3>
              <p className="text-sm text-gray-500">Customize your interface and notification settings.</p>
            </div>
            
            <div className="space-y-6 max-w-lg">
              <div>
                <h4 className="text-sm font-semibold text-gray-900 mb-3">Appearance</h4>
                <div className="space-y-3">
                  <div className="flex items-center justify-between p-4 rounded-lg border border-gray-200 bg-gray-50/50 relative overflow-hidden">
                    <div className="z-10">
                      <span className="block text-sm font-medium text-gray-700 mb-1">Theme</span>
                      <span className="block text-xs text-gray-500">Light / Dark Mode will be available in a future update.</span>
                    </div>
                    <span className="text-xs font-semibold bg-gray-200 text-gray-600 px-2 py-1 rounded z-10 whitespace-nowrap">Coming Soon</span>
                  </div>
                </div>
              </div>

              <div>
                <h4 className="text-sm font-semibold text-gray-900 mb-3">Alerts</h4>
                <div className="space-y-3">
                  <div className="flex items-center justify-between p-4 rounded-lg border border-gray-200 bg-gray-50/50 relative overflow-hidden">
                    <div className="z-10">
                      <span className="block text-sm font-medium text-gray-700 mb-1">Notifications</span>
                      <span className="block text-xs text-gray-500">Notification preferences will be available once alerts are implemented.</span>
                    </div>
                    <span className="text-xs font-semibold bg-gray-200 text-gray-600 px-2 py-1 rounded z-10 whitespace-nowrap">Coming Soon</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        );
      
      case "about":
        return (
          <div className="space-y-8 animate-fade-in">
            <div>
              <h3 className="text-xl font-bold text-gray-900 mb-1">About</h3>
              <p className="text-sm text-gray-500">System information and credits.</p>
            </div>
            
            <div className="flex flex-col items-center justify-center text-center space-y-4 py-8 bg-gray-50/50 rounded-xl border border-gray-100">
              <div className="w-16 h-16 bg-primary/10 rounded-2xl flex items-center justify-center text-primary mb-2">
                <Info className="w-8 h-8" />
              </div>
              <div>
                <h2 className="text-xl font-bold text-gray-900">CO-PO Attainment System</h2>
                <p className="text-sm text-gray-500 mt-1">Version 1.2.0</p>
              </div>
              <p className="text-sm text-gray-600 max-w-sm leading-relaxed">
                An automated system designed to seamlessly map, calculate, and analyze Course Outcomes and Program Outcomes for academic institutions.
              </p>
              <div className="w-full max-w-xs h-px bg-gray-200 my-2"></div>
              <p className="text-xs text-gray-400">
                &copy; 2026 Academic Development Team.<br/> All rights reserved.
              </p>
            </div>
          </div>
        );

      case "help":
        return (
          <div className="space-y-8 animate-fade-in">
            <div>
              <h3 className="text-xl font-bold text-gray-900 mb-1">Help & Support</h3>
              <p className="text-sm text-gray-500">Find answers and get assistance.</p>
            </div>
            <div className="space-y-3 max-w-md">
              <Button variant="outline" className="w-full justify-start text-gray-700 h-12">Frequently Asked Questions (FAQ)</Button>
              <Button variant="outline" className="w-full justify-start text-gray-700 h-12">Contact Support</Button>
              <Button variant="outline" className="w-full justify-start text-gray-700 h-12">Report an Issue</Button>
            </div>
          </div>
        );
    }
  };

  return (
    <>
      <Modal 
        isOpen={isOpen && !showLogoutConfirm} 
        onClose={onClose} 
        className="w-[min(95vw,1000px)] p-0 overflow-hidden"
        contentClassName="p-0"
      >
        <div className="flex h-[80vh] max-h-[750px] flex-col md:flex-row">
          {/* Left Sidebar */}
          <div className="w-full md:w-[240px] bg-white border-r border-gray-100 flex flex-col overflow-y-auto shrink-0">
            {/* Header / Avatar Info */}
            <div className="p-6 pb-2">
              <div className="flex items-center gap-3 bg-slate-800 p-3.5 rounded-2xl shadow-sm">
                <Avatar name={teacherInfo.name} size="md" src={photoPreview} />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-semibold text-white truncate">{teacherInfo.name}</p>
                  <p className="text-xs text-white/80 truncate">{teacherInfo.id}</p>
                </div>
              </div>
            </div>

            {/* Nav Sections */}
            <div className="flex-1 py-4 px-3 space-y-6">
              <div>
                <h4 className="px-3 text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">General</h4>
                <nav className="space-y-1">
                  <button onClick={() => setActiveTab("profile")} className={cn("w-full flex items-center px-3 py-2 text-sm rounded-md transition-colors", activeTab === "profile" ? "bg-primary/10 text-primary font-medium" : "text-gray-700 hover:bg-gray-100")}>Profile</button>
                </nav>
              </div>
              
              <div>
                <h4 className="px-3 text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">System</h4>
                <nav className="space-y-1">
                  <button onClick={() => setActiveTab("appearance")} className={cn("w-full flex items-center px-3 py-2 text-sm rounded-md transition-colors", activeTab === "appearance" ? "bg-primary/10 text-primary font-medium" : "text-gray-700 hover:bg-gray-100")}>Appearance & Alerts</button>
                  <button onClick={() => setActiveTab("about")} className={cn("w-full flex items-center px-3 py-2 text-sm rounded-md transition-colors", activeTab === "about" ? "bg-primary/10 text-primary font-medium" : "text-gray-700 hover:bg-gray-100")}>About</button>
                  <button onClick={() => setActiveTab("help")} className={cn("w-full flex items-center px-3 py-2 text-sm rounded-md transition-colors", activeTab === "help" ? "bg-primary/10 text-primary font-medium" : "text-gray-700 hover:bg-gray-100")}>Help</button>
                </nav>
              </div>
            </div>

            {/* Bottom Actions */}
            <div className="p-3 border-t border-gray-200 mt-auto">
              <button 
                onClick={() => setShowLogoutConfirm(true)} 
                className="w-full flex items-center px-3 py-2 text-sm font-medium text-primary rounded-md hover:bg-primary/10 transition-colors group"
              >
                <LogOut className="w-4 h-4 mr-2 group-hover:-translate-x-1 transition-transform" /> Sign Out
              </button>
            </div>
          </div>

          {/* Right Content Area */}
          <div className="flex-1 bg-white overflow-y-auto p-6 relative">
            <div className="absolute top-6 right-6 z-10">
              <ModalCloseButton onClick={onClose} />
            </div>

            {renderContent()}
          </div>
        </div>
      </Modal>

      {/* Logout Confirmation Modal Overlay */}
      <Modal 
        isOpen={showLogoutConfirm} 
        onClose={() => setShowLogoutConfirm(false)} 
        title="Sign Out"
        className="z-[60]" /* Ensure it renders above if needed, though they don't overlap actively */
      >
        <div className="space-y-6">
          <div className="flex gap-4 items-start">
            <div className="p-3 bg-primary/10 text-primary rounded-full shrink-0">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <div>
              <p className="text-sm text-gray-700 leading-relaxed mt-1">
                Are you sure you want to sign out? You will need to log back in to access your classes and assessments.
              </p>
            </div>
          </div>
          
          <div className="flex justify-end gap-3 pt-4 border-t border-gray-100">
            <Button type="button" variant="outline" onClick={() => setShowLogoutConfirm(false)} disabled={submitting}>
              Cancel
            </Button>
            <Button type="button" variant="primary" onClick={handleLogout} disabled={submitting}>
              {submitting ? "Signing out..." : "Yes, Sign Out"}
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
