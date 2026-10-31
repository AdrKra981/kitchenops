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
        Schema::create('supplier_prices', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->uuid('supplier_id');
            $table->uuid('product_id');
            $table->foreign(['tenant_id', 'supplier_id'])->references(['tenant_id', 'id'])->on('suppliers');
            $table->foreign(['tenant_id', 'product_id'])->references(['tenant_id', 'id'])->on('products');
            $table->char('currency', 3);
            $table->decimal('price', 12, 4);
            $table->date('valid_from');
            $table->date('valid_to')->nullable();
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['tenant_id', 'id']);
        });

        DB::statement(<<<'SQL'
            ALTER TABLE supplier_prices
                ADD CONSTRAINT supplier_prices_currency_check CHECK (currency ~ '^[A-Z]{3}$');
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE supplier_prices
                ADD CONSTRAINT supplier_prices_price_positive CHECK (price > 0);
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE supplier_prices
                ADD CONSTRAINT supplier_prices_valid_period_check CHECK (valid_to IS NULL OR valid_to > valid_from);
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE supplier_prices
                ADD CONSTRAINT supplier_prices_no_overlap
                EXCLUDE USING gist (
                    tenant_id   WITH =,
                    supplier_id WITH =,
                    product_id  WITH =,
                    daterange(valid_from, valid_to, '[)') WITH &&
                );
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_supplier_prices ON supplier_prices
            USING (tenant_id = current_tenant_id())
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);
        DB::statement("ALTER TABLE supplier_prices ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE supplier_prices FORCE ROW LEVEL SECURITY");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('supplier_prices');
    }
};
