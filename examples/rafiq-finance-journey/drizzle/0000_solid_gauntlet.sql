CREATE TABLE `feedback_counts` (
	`month` text NOT NULL,
	`metric` text NOT NULL,
	`answer` text NOT NULL,
	`count` integer DEFAULT 0 NOT NULL,
	PRIMARY KEY(`month`, `metric`, `answer`)
);
