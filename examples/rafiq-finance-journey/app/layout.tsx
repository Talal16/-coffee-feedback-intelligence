import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {title:"رفيق المال | رحلة 2027",description:"خطتك المالية على مراحل، ومراجعة شهرية بدون بيانات شخصية.",icons:{icon:"/rafiq.png"},manifest:"/manifest.webmanifest"};
export default function RootLayout({children}:{children:React.ReactNode}) {
 return <html lang="ar" dir="rtl"><body>{children}</body></html>;
}
