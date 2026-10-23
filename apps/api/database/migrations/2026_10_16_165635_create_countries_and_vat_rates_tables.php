<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        Schema::create('countries', function (Blueprint $table) {
            $table->char('code', 2)->primary();
            $table->string('name');
            $table->char('currency', 3);
            $table->string('timezone');
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();
        });

        Schema::create('vat_rates', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->char('country_code', 2);
            $table->foreign('country_code')->references('code')->on('countries');
            $table->string('category')->default('standard');
            $table->decimal('rate', 5, 2);
            $table->date('valid_from');
            $table->date('valid_to')->nullable();
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();
        });

        DB::statement(<<<'SQL'
            ALTER TABLE vat_rates
                ADD CONSTRAINT vat_rates_rate_range CHECK (rate >= 0 AND rate <= 100);
        SQL);
        DB::statement(<<<'SQL'
            ALTER TABLE vat_rates
                ADD CONSTRAINT vat_rates_unique_country_category_valid_from UNIQUE (country_code, category, valid_from)
        SQL);
        DB::statement(<<<'SQL'
            ALTER TABLE vat_rates
                ADD CONSTRAINT vat_rates_valid_period CHECK (valid_to IS NULL OR valid_to > valid_from)
        SQL);
        DB::statement(<<<'SQL'
              ALTER TABLE countries ADD CONSTRAINT countries_code_format CHECK (code ~ '^[A-Z]{2}$')
        SQL);
        DB::statement("REVOKE INSERT, UPDATE, DELETE ON countries, vat_rates FROM kitchenops_app");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('vat_rates');
        Schema::dropIfExists('countries');
    }
};
