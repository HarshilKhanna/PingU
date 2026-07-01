"use client";

import { Breadcrumb, BreadcrumbItem, BreadcrumbList, BreadcrumbPage } from "@/components/ui/breadcrumb";
import { Card, CardContent } from "@/components/ui/card";
import { motion } from "framer-motion";
import { ChevronRight, Clock, Globe, CalendarRange } from "lucide-react";
import Link from "next/link";

export default function GeneralSettingsPage() {
  const container = {
    hidden: { opacity: 0 },
    show: {
      opacity: 1,
      transition: { staggerChildren: 0.1 },
    },
  };

  const itemAnim = {
    hidden: { opacity: 0, y: 10 },
    show: { opacity: 1, y: 0 },
  };

  const settingsRows = [
    { icon: Clock, title: "Change check frequency", desc: "Adjust how often PingU pings your monitors.", href: "#" },
    { icon: Globe, title: "Manage regions", desc: "Select which geographical locations to check from.", href: "#" },
    { icon: CalendarRange, title: "Scheduled maintenance windows", desc: "Pause alerts during planned infrastructure downtime.", href: "#" },
  ];

  return (
    <div className="space-y-8 max-w-3xl mx-auto w-full pb-10">
      <div className="flex items-center justify-between">
        <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbPage>Account Settings</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
      </div>

      <div>
        <h1 className="text-3xl font-bold tracking-tight">Settings</h1>
        <p className="text-muted-foreground mt-2">Configure your monitoring defaults and account preferences.</p>
      </div>

      <motion.div variants={container} initial="hidden" animate="show">
        <Card className="bg-card border-border overflow-hidden">
          <CardContent className="p-0 divide-y divide-border/50">
            {settingsRows.map((row, i) => (
              <motion.div key={i} variants={itemAnim}>
                <Link href={row.href} className="flex items-center p-6 hover:bg-muted/50 transition-colors group">
                  <div className="w-10 h-10 rounded-full bg-secondary flex items-center justify-center shrink-0">
                    <row.icon className="w-5 h-5 text-foreground" />
                  </div>
                  <div className="ml-4 flex-1">
                    <h3 className="font-semibold text-foreground group-hover:underline underline-offset-4">{row.title}</h3>
                    <p className="text-sm text-muted-foreground">{row.desc}</p>
                  </div>
                  <ChevronRight className="w-5 h-5 text-muted-foreground" />
                </Link>
              </motion.div>
            ))}
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}
