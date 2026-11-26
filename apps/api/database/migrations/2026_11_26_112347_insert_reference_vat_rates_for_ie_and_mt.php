<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        DB::statement(<<<'SQL'
            INSERT INTO countries (code, name, currency, timezone) VALUES 
                ('IE', 'Ireland', 'EUR', 'Europe/Dublin'),
                ('MT', 'Malta', 'EUR', 'Europe/Malta');
        SQL);
        DB::statement(<<<'SQL'
            INSERT INTO vat_rates (country_code, category, rate, valid_from) VALUES 
                ('IE', 'standard', 23.00, DATE '2026-01-01'),
                ('IE', 'reduced', 13.50, DATE '2026-01-01'),
                ('IE', 'second_reduced', 9.00, DATE '2026-01-01'),
                ('IE', 'livestock', 4.80, DATE '2026-01-01'),
                ('IE', 'zero', 0.00, DATE '2026-01-01'),
                ('MT', 'standard', 18.00, DATE '2026-01-01'),
                ('MT', 'reduced_12', 12.00, DATE '2026-01-01'),
                ('MT', 'reduced_7', 7.00, DATE '2026-01-01'),
                ('MT', 'reduced_5', 5.00, DATE '2026-01-01'),
                ('MT', 'zero', 0.00, DATE '2026-01-01');
        SQL);
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement(<<<'SQL'
            DELETE FROM vat_rates WHERE country_code IN ('IE', 'MT') AND valid_from = DATE '2026-01-01';
        SQL);
        DB::statement(<<<'SQL'
            DELETE FROM countries WHERE code IN ('IE', 'MT');
        SQL);
    }
};
